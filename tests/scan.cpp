// SPDX-License-Identifier: GPL-2.0-or-later
#include "fastscan.h"
#include <algorithm>
#include <cstdio>
#include <string>

int main() {
    for (std::string_view alphabet : {" \r\n\t0123456789-+./CJQSWcefhjlmnqrswGR",
                                      " \r\n\t0123456789-+./CJQSWcefhjlmnqrswGRg", "0123456789-. \n\r\t"}) {
        const AsciiSet allowed(alphabet);
        for (size_t size : {0, 1, 31, 32, 33, 63, 64, 65, 95, 96, 97, 129}) {
            std::string buffer(7 + size, '0');
            const auto bytes = std::string_view(buffer).substr(7);
            if (allowed.prefix(bytes) != size)
                return 1;
            for (size_t pos = 0; pos < size; ++pos) {
                for (int ch = 0; ch <= 255; ++ch) {
                    buffer[7 + pos] = static_cast<char>(ch);
                    const size_t expected =
                        alphabet.find(static_cast<char>(ch)) == alphabet.npos ? pos : size;
                    if (allowed.prefix(bytes) != expected) {
                        std::fprintf(stderr, "size %zu position %zu byte %d\n", size, pos, ch);
                        return 1;
                    }
                }
                buffer[7 + pos] = '0';
            }
        }
    }
    // string_view::npos must not wrap when adding the three-byte length.
    if (find_triple("abc", "abc", std::string_view::npos) != std::string_view::npos)
        return 4;

    // The two searches, against std::string_view, with the match at every
    // offset of buffers around the vector block sizes.
    for (size_t size :
         {0, 1, 2, 3, 4, 31, 32, 33, 34, 35, 63, 64, 65, 66, 67, 95, 96, 97, 98, 99, 131, 200}) {
        std::string buffer(5 + size, 'x');
        const auto bytes = std::string_view(buffer).substr(5);
        for (size_t start = 0; start <= size + 1; start += start < 4 ? 1 : 29) {
            const size_t none = start < size ? size : start;
            if (find_either(bytes, start, 'q', 'Q') != none ||
                find_triple(bytes, " l\n", start) != bytes.npos)
                return 2;
            for (size_t pos = 0; pos < size; ++pos) {
                for (char mark : {'q', 'Q'}) {
                    buffer[5 + pos] = mark;
                    const size_t expected = pos >= start ? pos : none;
                    if (find_either(bytes, start, 'q', 'Q') != expected) {
                        std::fprintf(stderr, "either: size %zu start %zu position %zu\n", size, start, pos);
                        return 2;
                    }
                }
                buffer[5 + pos] = 'x';
                if (pos + 3 > size)
                    continue;
                // A full match, and near misses in front of it and after it.
                std::copy_n(" l\n", 3, buffer.data() + 5 + pos);
                if (pos >= 2)
                    std::copy_n(" l", 2, buffer.data() + 5 + pos - 2);
                if (pos + 5 <= size)
                    std::copy_n(" l", 2, buffer.data() + 5 + pos + 3);
                if (find_triple(bytes, " l\n", start) != bytes.find(" l\n", start)) {
                    std::fprintf(stderr, "triple: size %zu start %zu position %zu\n", size, start, pos);
                    return 2;
                }
                std::fill(buffer.begin(), buffer.end(), 'x');
            }
        }
    }
    return 0;
}
