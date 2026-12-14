// SPDX-License-Identifier: GPL-2.0-or-later
// Small allocations use 64 KiB slabs, one size class per slab. Released
// blocks form a free list. Empty slabs can serve other classes or return
// their physical pages to Linux between documents.
//
// Each worker is single-threaded. If glibc detects a second thread, slab
// updates take a mutex. Only enable the arena when the C and C++ allocation
// functions all resolve to this implementation (see owns_allocation_symbols()).

#include <cstddef> // Exposes the glibc feature macros before the platform guard.

#if defined(__has_feature)
#if __has_feature(address_sanitizer) || __has_feature(thread_sanitizer)
#define INKSKIM_INSTRUMENTED
#endif
#endif

#if !defined(INKSKIM_INSTRUMENTED) && defined(__GLIBC__) && defined(__linux__) &&                            \
    !defined(INKSKIM_SYSTEM_ALLOCATOR) && !defined(__SANITIZE_ADDRESS__) && !defined(__SANITIZE_THREAD__)
#if __GLIBC_PREREQ(2, 32) && (defined(__x86_64__) || defined(__aarch64__))
#define INKSKIM_ALLOCATOR
#endif
#endif

#ifdef INKSKIM_ALLOCATOR

#include <cerrno>
#include <cstdint>
#include <cstring>
#include <dlfcn.h>
#include <malloc.h>
#include <new>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/single_threaded.h>
#include <unistd.h>

extern "C" {
void *__libc_malloc(size_t);
void *__libc_calloc(size_t, size_t);
void *__libc_realloc(void *, size_t);
void *__libc_memalign(size_t, size_t);
void __libc_free(void *);
}

#define likely(x) __builtin_expect(!!(x), 1)
#define unlikely(x) __builtin_expect(!!(x), 0)
#define EXPORT __attribute__((visibility("default"), used))

namespace {

constexpr size_t slab_shift = 16;
constexpr size_t slab_size = size_t(1) << slab_shift;
constexpr size_t small_max = 16384;
constexpr unsigned classes = 80; // 16, 32 .. 1024, then four per doubling
constexpr size_t alignment = 16;

struct Slab {
    char *free;  // released blocks, linked through their first word
    char *fresh; // next block that has never been handed out
    char *end;
    Slab *next, *prev; // among the slabs of its class with room, or in a pool
    uint32_t used;     // blocks handed out
    uint8_t size_class;
    bool listed; // in the list of its class
};

constexpr size_t class_size(unsigned c) {
    return c < 64 ? (c + 1) * 16 : (size_t(1024) << ((c - 64) / 4)) / 4 * (5 + (c - 64) % 4);
}

struct Sizes {
    uint16_t of[classes];
    constexpr Sizes() : of() {
        for (unsigned c = 0; c < classes; ++c)
            of[c] = static_cast<uint16_t>(class_size(c));
    }
};
constexpr Sizes sizes;
static_assert(sizes.of[63] == 1024 && sizes.of[64] == 1280 && sizes.of[67] == 2048 &&
              sizes.of[79] == small_max);

// Inverse of class_size for 1 <= n <= small_max.
inline unsigned class_of(size_t n) {
    if (likely(n <= 1024))
        return static_cast<unsigned>((n - 1) >> 4);
    const unsigned log = 63 - __builtin_clzl(n - 1);
    return 64 + (log - 10) * 4 + (((n - 1) >> (log - 2)) & 3);
}

// Every size class starts at this sentinel so the fast path needs no null check.
Slab empty_sentinel;

struct Current {
    Slab *slab[classes];
    constexpr Current() : slab() {
        for (Slab *&s : slab)
            s = &empty_sentinel;
    }
};
Current current;

Slab *available[classes]; // non-current slabs with free blocks
Slab *slabs;              // one entry per slab of the arena
uintptr_t arena;          // address of the first slab; all blocks lie above it
size_t arena_size;        // zero until the arena exists
size_t slab_count, slabs_used;
// Empty slabs stay mapped. Warm slabs retain their pages for reuse.
Slab *warm, *cold;
size_t warm_count;
enum class ArenaState { uninitialized, enabled, libc };
ArenaState arena_state = ArenaState::uninitialized;
pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

// An arena block must never reach glibc's free. Check that the process
// resolves all four allocation functions to our replacements.
bool owns_allocation_symbols() {
    return dlsym(RTLD_DEFAULT, "malloc") == reinterpret_cast<void *>(&malloc) &&
           dlsym(RTLD_DEFAULT, "free") == reinterpret_cast<void *>(&free) &&
           dlsym(RTLD_DEFAULT, "realloc") == reinterpret_cast<void *>(&realloc) &&
           dlsym(RTLD_DEFAULT, "calloc") == reinterpret_cast<void *>(&calloc);
}

__attribute__((noinline, cold)) bool ensure_arena() {
    if (arena_state != ArenaState::uninitialized)
        return arena_state == ArenaState::enabled;
    // Symbol lookup can allocate. Route nested calls through glibc during setup.
    arena_state = ArenaState::libc;
    if (!owns_allocation_symbols())
        return false;
    // Reserve virtual addresses. Pages are committed on first write.
    // Use at most one eighth of a finite address-space limit.
    size_t max_reserve = size_t(8) << 30;
    rlimit limit;
    if (getrlimit(RLIMIT_AS, &limit) == 0 && limit.rlim_cur != RLIM_INFINITY) {
        while (max_reserve > limit.rlim_cur / 8)
            max_reserve >>= 2;
    }
    constexpr size_t min_reserve = size_t(256) << 20;
    for (size_t reserve = max_reserve; reserve >= min_reserve; reserve >>= 2) {
        const size_t count = reserve >> slab_shift;
        const size_t table = (count * sizeof(Slab) + slab_size - 1) & ~(slab_size - 1);
        const size_t length = table + reserve + slab_size;
        void *base =
            mmap(nullptr, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
        if (base == MAP_FAILED)
            continue;
        const uintptr_t start = (reinterpret_cast<uintptr_t>(base) + slab_size - 1) & ~(slab_size - 1);
        slabs = reinterpret_cast<Slab *>(start);
        slab_count = count;
        arena = start + table;
        arena_size = reserve;
        arena_state = ArenaState::enabled;
        return true;
    }
    return false;
}

inline char *slab_start(const Slab *slab) {
    return reinterpret_cast<char *>(arena + (static_cast<size_t>(slab - slabs) << slab_shift));
}

inline void link_available(unsigned c, Slab *slab) {
    slab->prev = nullptr;
    slab->next = available[c];
    if (available[c])
        available[c]->prev = slab;
    available[c] = slab;
    slab->listed = true;
}

inline void unlink_available(unsigned c, Slab *slab) {
    if (slab->prev)
        slab->prev->next = slab->next;
    else
        available[c] = slab->next;
    if (slab->next)
        slab->next->prev = slab->prev;
    slab->listed = false;
}

// The slab in use for class c has no released block.
__attribute__((noinline)) void *refill_class(unsigned c) {
    const size_t size = sizes.of[c];
    Slab *slab = current.slab[c];
    if (slab->fresh != slab->end) {
        char *block = slab->fresh;
        slab->fresh += size;
        ++slab->used;
        return block;
    }
    // Full slabs rejoin the available list when a block is released.
    // Prefer a partially used slab of this class over an empty one.
    Slab *next = available[c];
    if (next) {
        unlink_available(c, next);
    } else {
        if (warm) {
            next = warm;
            warm = next->next;
            --warm_count;
        } else if (cold) {
            next = cold;
            cold = next->next;
        } else if (ensure_arena() && slabs_used < slab_count) {
            next = &slabs[slabs_used++];
        } else {
            return __libc_malloc(size);
        }
        char *start = slab_start(next);
        next->free = nullptr;
        next->fresh = start;
        next->end = start + slab_size / size * size;
        next->used = 0;
        next->size_class = static_cast<uint8_t>(c);
        next->listed = false;
    }
    current.slab[c] = next;
    char *block = next->free;
    if (block) {
        next->free = *reinterpret_cast<char **>(block);
    } else {
        block = next->fresh;
        next->fresh += size;
    }
    ++next->used;
    return block;
}

// A slab just gained its first reusable block or released its last live one.
__attribute__((noinline)) void recycle_slab(Slab *slab) {
    const unsigned c = slab->size_class;
    if (slab == current.slab[c]) {
        if (!slab->used) {
            // Reuse the empty slab in address order.
            slab->free = nullptr;
            slab->fresh = slab_start(slab);
        }
        return;
    }
    if (!slab->used) {
        if (slab->listed)
            unlink_available(c, slab);
        slab->next = warm;
        warm = slab;
        ++warm_count;
    } else if (!slab->listed) {
        link_available(c, slab);
    }
}

inline void *take_block(size_t n) {
    if (likely(n - 1 < small_max)) {
        const unsigned c = class_of(n);
        Slab *slab = current.slab[c];
        char *block = slab->free;
        if (likely(block != nullptr)) {
            slab->free = *reinterpret_cast<char **>(block);
            ++slab->used;
            return block;
        }
        return refill_class(c);
    }
    return n ? __libc_malloc(n) : take_block(1);
}

inline void return_block(void *block, Slab *slab) {
    char *released = slab->free;
    *reinterpret_cast<char **>(block) = released;
    slab->free = static_cast<char *>(block);
    if (unlikely(--slab->used == 0) || unlikely(released == nullptr))
        recycle_slab(slab);
}

__attribute__((noinline, cold)) void *take_locked(size_t n) {
    pthread_mutex_lock(&lock);
    void *block = take_block(n);
    pthread_mutex_unlock(&lock);
    return block;
}

__attribute__((noinline, cold)) void give_locked(void *block, Slab *slab) {
    pthread_mutex_lock(&lock);
    return_block(block, slab);
    pthread_mutex_unlock(&lock);
}

inline void *allocate(size_t n) {
    if (unlikely(!__libc_single_threaded))
        return take_locked(n);
    return take_block(n);
}

inline void release(void *block) {
    const size_t offset = reinterpret_cast<uintptr_t>(block) - arena;
    if (unlikely(offset >= arena_size)) {
        __libc_free(block);
        return;
    }
    Slab *slab = &slabs[offset >> slab_shift];
    if (unlikely(!__libc_single_threaded)) {
        give_locked(block, slab);
        return;
    }
    return_block(block, slab);
}

// The size of the block, or zero for one the C library made.
inline size_t arena_block_size(const void *block) {
    const size_t offset = reinterpret_cast<uintptr_t>(block) - arena;
    return offset < arena_size ? sizes.of[slabs[offset >> slab_shift].size_class] : 0;
}

void *aligned(size_t align, size_t n) {
    return align <= alignment ? allocate(n) : __libc_memalign(align, n);
}

// Throwing operator new retries after the application's allocation handler runs.
void *allocate_object(size_t size, size_t align = alignment) {
    for (;;) {
        if (void *block = aligned(align, size))
            return block;
        const std::new_handler handler = std::get_new_handler();
        if (!handler)
            throw std::bad_alloc();
        handler();
    }
}

} // namespace

// Return free memory beyond <keep> bytes to the system. The worker calls
// this between documents.
void inkskim_release_memory(size_t keep) {
    // Apply the same reserve to glibc's heap for large allocations.
    malloc_trim(keep);
    if (!__libc_single_threaded)
        return;
    // Empty current slabs are free too. Return them to the shared pool
    // before applying the reserve, without moving any live allocation.
    for (Slab *&slot : current.slab) {
        if (slot != &empty_sentinel && !slot->used) {
            Slab *empty = slot;
            slot = &empty_sentinel;
            recycle_slab(empty);
        }
    }
    if (warm_count <= (keep >> slab_shift))
        return;
    // Refill in address order. Keep the lowest warm slabs together
    // and discard each contiguous unused range with a single call, even
    // when it spans pages already returned on an earlier request.
    constexpr uint32_t unused = ~uint32_t(0);
    for (Slab *s = warm; s; s = s->next)
        s->used = unused;
    Slab **warm_tail = &warm;
    Slab **cold_tail = &cold;
    warm_count = 0;
    size_t begin = slabs_used, end = 0;
    auto discard = [&]() {
        if (begin < end)
            madvise(slab_start(&slabs[begin]), (end - begin) << slab_shift, MADV_DONTNEED);
        begin = slabs_used;
    };
    for (size_t i = 0; i < slabs_used; ++i) {
        Slab *s = &slabs[i];
        if (s->used == unused) {
            s->used = 0;
            if (warm_count < (keep >> slab_shift)) {
                ++warm_count;
                *warm_tail = s;
                warm_tail = &s->next;
                continue;
            }
            if (begin == slabs_used)
                begin = i;
            end = i + 1;
        }
        if (s->used) {
            discard();
        } else {
            *cold_tail = s;
            cold_tail = &s->next;
        }
    }
    discard();
    *warm_tail = *cold_tail = nullptr;
}

extern "C" {

EXPORT void *malloc(size_t n) {
    return allocate(n);
}

EXPORT void free(void *block) {
    release(block);
}

// Keep sized deallocation on the same path as free().
EXPORT void free_sized(void *block, size_t) {
    release(block);
}

EXPORT void free_aligned_sized(void *block, size_t, size_t) {
    release(block);
}

EXPORT void *calloc(size_t count, size_t size) {
    size_t n;
    if (unlikely(__builtin_mul_overflow(count, size, &n))) {
        errno = ENOMEM;
        return nullptr;
    }
    if (n > small_max)
        return __libc_calloc(count, size);
    void *block = allocate(n);
    // Both recycled slabs and glibc fallback blocks can contain old data.
    if (likely(block != nullptr))
        memset(block, 0, n);
    return block;
}

EXPORT void *realloc(void *block, size_t n) {
    if (!block)
        return allocate(n);
    const size_t capacity = arena_block_size(block);
    if (!capacity)
        return __libc_realloc(block, n);
    if (!n) {
        release(block);
        return nullptr;
    }
    if (n <= capacity) {
        // Only shrink blocks that would waste most of a large allocation.
        if (n > capacity / 4 || capacity <= 256)
            return block;
        void *smaller = allocate(n);
        if (unlikely(!smaller))
            return block;
        memcpy(smaller, block, n);
        release(block);
        return smaller;
    }
    void *larger = allocate(n);
    if (unlikely(!larger))
        return nullptr;
    memcpy(larger, block, capacity);
    release(block);
    return larger;
}

EXPORT void *reallocarray(void *block, size_t count, size_t size) {
    size_t n;
    if (unlikely(__builtin_mul_overflow(count, size, &n))) {
        errno = ENOMEM;
        return nullptr;
    }
    return realloc(block, n);
}

EXPORT void *memalign(size_t align, size_t n) {
    return aligned(align, n);
}

EXPORT void *aligned_alloc(size_t align, size_t n) {
    if (!align || (align & (align - 1))) {
        errno = EINVAL;
        return nullptr;
    }
    return aligned(align, n);
}

EXPORT int posix_memalign(void **result, size_t align, size_t n) {
    if (align % sizeof(void *) || !align || (align & (align - 1)))
        return EINVAL;
    const int saved = errno;
    void *block = aligned(align, n);
    errno = saved;
    if (!block)
        return ENOMEM;
    *result = block;
    return 0;
}

EXPORT void *valloc(size_t n) {
    return __libc_memalign(static_cast<size_t>(sysconf(_SC_PAGESIZE)), n);
}

EXPORT void *pvalloc(size_t n) {
    const long size = sysconf(_SC_PAGESIZE);
    if (size <= 0 || n > SIZE_MAX - (size_t(size) - 1)) {
        errno = ENOMEM;
        return nullptr;
    }
    const size_t page = size_t(size);
    return __libc_memalign(page, n ? (n + (page - 1)) & ~(page - 1) : page);
}

EXPORT size_t malloc_usable_size(void *block) {
    if (!block)
        return 0;
    if (const size_t capacity = arena_block_size(block))
        return capacity;
    static size_t (*const original)(void *) =
        reinterpret_cast<size_t (*)(void *)>(dlsym(RTLD_NEXT, "malloc_usable_size"));
    return original ? original(block) : 0;
}

} // extern "C"

EXPORT void *operator new(size_t n) {
    return allocate_object(n);
}
EXPORT void *operator new[](size_t n) {
    return allocate_object(n);
}
EXPORT void *operator new(size_t n, const std::nothrow_t &) noexcept {
    return allocate(n);
}
EXPORT void *operator new[](size_t n, const std::nothrow_t &) noexcept {
    return allocate(n);
}
EXPORT void *operator new(size_t n, std::align_val_t align) {
    return allocate_object(n, static_cast<size_t>(align));
}
EXPORT void *operator new[](size_t n, std::align_val_t align) {
    return allocate_object(n, static_cast<size_t>(align));
}
EXPORT void *operator new(size_t n, std::align_val_t align, const std::nothrow_t &) noexcept {
    return aligned(static_cast<size_t>(align), n);
}
EXPORT void *operator new[](size_t n, std::align_val_t align, const std::nothrow_t &) noexcept {
    return aligned(static_cast<size_t>(align), n);
}
EXPORT void operator delete(void *block) noexcept {
    release(block);
}
EXPORT void operator delete[](void *block) noexcept {
    release(block);
}
EXPORT void operator delete(void *block, size_t) noexcept {
    release(block);
}
EXPORT void operator delete[](void *block, size_t) noexcept {
    release(block);
}
EXPORT void operator delete(void *block, const std::nothrow_t &) noexcept {
    release(block);
}
EXPORT void operator delete[](void *block, const std::nothrow_t &) noexcept {
    release(block);
}
EXPORT void operator delete(void *block, std::align_val_t) noexcept {
    release(block);
}
EXPORT void operator delete[](void *block, std::align_val_t) noexcept {
    release(block);
}
EXPORT void operator delete(void *block, size_t, std::align_val_t) noexcept {
    release(block);
}
EXPORT void operator delete[](void *block, size_t, std::align_val_t) noexcept {
    release(block);
}
EXPORT void operator delete(void *block, std::align_val_t, const std::nothrow_t &) noexcept {
    release(block);
}
EXPORT void operator delete[](void *block, std::align_val_t, const std::nothrow_t &) noexcept {
    release(block);
}

#else

void inkskim_release_memory(size_t) {}

#endif
