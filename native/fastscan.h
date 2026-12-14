// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <array>
#include <cstddef>
#include <string_view>
#if (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__)) &&               \
    !defined(INKSKIM_SCALAR)
#define INKSKIM_X86_SCAN
#include <immintrin.h>
#endif

namespace {
// The compactors accept this conservative subset of PDF whitespace.
constexpr bool scan_space(char c) {
    return c == ' ' || c == '\n' || c == '\r' || c == '\t';
}

// Return the length of the leading run of allowed ASCII bytes. Every
// non-ASCII byte stops the scan, including in the vector path.
class AsciiSet {
    std::array<bool, 256> allowed{};
#ifdef INKSKIM_X86_SCAN
    std::array<unsigned char, 16> masks{};

    __attribute__((target("avx2"))) size_t blocks(std::string_view bytes) const {
        const auto low = _mm256_set1_epi8(15);
        const auto bits =
            _mm256_broadcastsi128_si256(_mm_setr_epi8(1, 2, 4, 8, 16, 32, 64, -128, 0, 0, 0, 0, 0, 0, 0, 0));
        const auto table =
            _mm256_broadcastsi128_si256(_mm_loadu_si128(reinterpret_cast<const __m128i *>(masks.data())));
        size_t i = 0;
        for (; bytes.size() - i >= 32; i += 32) {
            const auto chars = _mm256_loadu_si256(reinterpret_cast<const __m256i *>(bytes.data() + i));
            // One mask per low nibble, one bit per high nibble. A shuffle
            // with a high-bit index also yields zero.
            const auto candidates = _mm256_shuffle_epi8(table, chars);
            const auto high = _mm256_and_si256(_mm256_srli_epi16(chars, 4), low);
            const auto match = _mm256_and_si256(candidates, _mm256_shuffle_epi8(bits, high));
            const auto stop = _mm256_cmpeq_epi8(match, _mm256_setzero_si256());
            const unsigned mask = _mm256_movemask_epi8(stop);
            if (mask)
                return i + __builtin_ctz(mask);
        }
        return i;
    }
#endif

  public:
    constexpr explicit AsciiSet(std::string_view chars) {
        for (unsigned char c : chars) {
            if (c < 128) {
                allowed[c] = true;
#ifdef INKSKIM_X86_SCAN
                masks[c & 15] |= 1u << (c >> 4);
#endif
            }
        }
    }

    size_t prefix(std::string_view bytes) const {
        size_t i = 0;
#ifdef INKSKIM_X86_SCAN
        if (bytes.size() >= 64 && __builtin_cpu_supports("avx2"))
            i = blocks(bytes);
#endif
        while (i < bytes.size() && allowed[static_cast<unsigned char>(bytes[i])])
            ++i;
        return i;
    }
};

#ifdef INKSKIM_X86_SCAN
__attribute__((target("avx2"))) inline size_t either_blocks(std::string_view bytes, size_t i, char a,
                                                            char b) {
    const auto first = _mm256_set1_epi8(a);
    const auto second = _mm256_set1_epi8(b);
    for (; bytes.size() - i >= 32; i += 32) {
        const auto chars = _mm256_loadu_si256(reinterpret_cast<const __m256i *>(bytes.data() + i));
        const unsigned mask = _mm256_movemask_epi8(
            _mm256_or_si256(_mm256_cmpeq_epi8(chars, first), _mm256_cmpeq_epi8(chars, second)));
        if (mask)
            return i + __builtin_ctz(mask);
    }
    return i;
}

__attribute__((target("avx2"))) inline size_t triple_blocks(std::string_view bytes, size_t i,
                                                            const char *needle) {
    const auto first = _mm256_set1_epi8(needle[0]);
    const auto second = _mm256_set1_epi8(needle[1]);
    const auto third = _mm256_set1_epi8(needle[2]);
    for (; bytes.size() - i >= 34; i += 32) {
        const char *p = bytes.data() + i;
        const auto match = _mm256_and_si256(
            _mm256_and_si256(
                _mm256_cmpeq_epi8(_mm256_loadu_si256(reinterpret_cast<const __m256i *>(p)), first),
                _mm256_cmpeq_epi8(_mm256_loadu_si256(reinterpret_cast<const __m256i *>(p + 1)), second)),
            _mm256_cmpeq_epi8(_mm256_loadu_si256(reinterpret_cast<const __m256i *>(p + 2)), third));
        const unsigned mask = _mm256_movemask_epi8(match);
        if (mask)
            return i + __builtin_ctz(mask);
    }
    return i;
}
#endif

// Return the first match or the end of the scan. A start beyond the
// buffer is already past the end and is returned unchanged.
inline size_t find_either(std::string_view bytes, size_t pos, char a, char b) {
#ifdef INKSKIM_X86_SCAN
    if (pos < bytes.size() && bytes.size() - pos >= 64 && __builtin_cpu_supports("avx2"))
        pos = either_blocks(bytes, pos, a, b);
#endif
    while (pos < bytes.size() && bytes[pos] != a && bytes[pos] != b)
        ++pos;
    return pos;
}

// std::string_view::find for a needle of three bytes. That function calls
// memchr for every occurrence of the first byte with this standard
// library, and the needles used here begin with a space.
inline size_t find_triple(std::string_view bytes, const char *needle, size_t pos = 0) {
    if (pos > bytes.size() || bytes.size() - pos < 3)
        return bytes.npos;
#ifdef INKSKIM_X86_SCAN
    if (bytes.size() - pos >= 66 && __builtin_cpu_supports("avx2"))
        pos = triple_blocks(bytes, pos, needle);
#endif
    for (; pos <= bytes.size() - 3; ++pos) {
        if (bytes[pos] == needle[0] && bytes[pos + 1] == needle[1] && bytes[pos + 2] == needle[2])
            return pos;
    }
    return bytes.npos;
}
} // namespace
#ifdef INKSKIM_X86_SCAN
#undef INKSKIM_X86_SCAN
#endif
