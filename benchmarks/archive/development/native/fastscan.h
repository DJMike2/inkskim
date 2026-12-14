// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <array>
#include <cstddef>
#include <string_view>
#if (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__)) && !defined(INKSKIM_SCALAR)
#define INKSKIM_X86_SCAN
#include <immintrin.h>
#endif

namespace {
// Return the length of the leading run of allowed ASCII bytes. Every
// non-ASCII byte stops the scan, including in the vector path.
class AsciiSet {
    std::array<bool, 256> allowed{};
#ifdef INKSKIM_X86_SCAN
    std::array<unsigned char, 16> masks{};

    __attribute__((target("avx2")))
    size_t blocks(std::string_view bytes) const {
        const auto low = _mm256_set1_epi8(15);
        const auto bits = _mm256_broadcastsi128_si256(_mm_setr_epi8(
            1, 2, 4, 8, 16, 32, 64, -128, 0, 0, 0, 0, 0, 0, 0, 0));
        const auto table = _mm256_broadcastsi128_si256(
            _mm_loadu_si128(reinterpret_cast<const __m128i *>(masks.data())));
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
} // namespace
#ifdef INKSKIM_X86_SCAN
#undef INKSKIM_X86_SCAN
#endif
