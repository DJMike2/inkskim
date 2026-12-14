// SPDX-License-Identifier: GPL-2.0-or-later
// Exercise the shipping allocator in its own executable, outside Python.
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <malloc.h>
#include <unistd.h>
#include <vector>

void inkskim_release_memory(size_t keep);

int main() {
    // Check that malloc actually resolves to this executable's replacement.
    Dl_info executable{}, allocator{};
    assert(dladdr(reinterpret_cast<void *>(&inkskim_release_memory), &executable));
    assert(dladdr(dlsym(RTLD_DEFAULT, "malloc"), &allocator));
    assert(allocator.dli_fbase == executable.dli_fbase);

    volatile size_t too_large = SIZE_MAX;
    errno = 0;
    assert(pvalloc(too_large) == nullptr && errno == ENOMEM);
    assert(calloc(too_large, 2) == nullptr && errno == ENOMEM);
    assert(aligned_alloc(3, 48) == nullptr && errno == EINVAL);
    void *ptr = nullptr;
    assert(posix_memalign(&ptr, 3, 48) == EINVAL && ptr == nullptr);
    assert(posix_memalign(&ptr, 128, 17) == 0 && uintptr_t(ptr) % 128 == 0);
    free(ptr);
    ptr = pvalloc(1);
    assert(ptr && uintptr_t(ptr) % sysconf(_SC_PAGESIZE) == 0);
    free(ptr);

    // Alternate releases and trims while every size class still has live blocks.
    std::vector<size_t> sizes;
    for (size_t n = 0; n <= 1025; ++n)
        sizes.push_back(n);
    for (size_t n = 1024; n <= 16384; n += 256)
        for (int d : {-1, 0, 1})
            sizes.push_back(n + d);
    for (unsigned round = 0; round < 4; ++round) {
        std::vector<unsigned char *> blocks;
        for (size_t n : sizes) {
            auto *p = static_cast<unsigned char *>(calloc(n, 1));
            assert(p && uintptr_t(p) % 16 == 0 && malloc_usable_size(p) >= n);
            for (size_t j = 0; j < n; ++j)
                assert(p[j] == 0);
            memset(p, int(n + round), n);
            blocks.push_back(p);
        }
        for (size_t i = 0; i < blocks.size(); i += 2)
            free(blocks[i]);
        inkskim_release_memory(round % 2 ? 1 << 20 : 0);
        for (size_t i = 1; i < blocks.size(); i += 2) {
            size_t n = sizes[i];
            auto *p = static_cast<unsigned char *>(realloc(blocks[i], 2 * n));
            assert(p && reallocarray(p, too_large, 3) == nullptr && errno == ENOMEM);
            for (size_t j = 0; j < n; ++j)
                assert(p[j] == static_cast<unsigned char>(n + round));
            auto *q = static_cast<unsigned char *>(realloc(p, n / 8 + 1));
            assert(q && q[0] == static_cast<unsigned char>(n + round));
            free(q);
        }
        inkskim_release_memory(0);
    }
}
