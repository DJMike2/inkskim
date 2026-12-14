// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include "fastscan.h"
#include <Lexer.h>
#include <Stream.h>
#include <algorithm>
#include <array>
#include <charconv>
#include <cstring>
#include <string>
#include <string_view>

namespace {
// The opening '[' has already been consumed. Reject references, strings,
// names and anything more complex than an array of numeric stroke arrays.
size_t stroke_end(std::string_view data, size_t pos) {
    static constexpr AsciiSet numbers("0123456789-. \n\r\t");
    bool nested = false;
    while (pos < data.size()) {
        pos += numbers.prefix(data.substr(pos));
        if (pos == data.size())
            break;
        const char c = data[pos++];
        if (c == ']') {
            if (!nested)
                return pos - 1;
            nested = false;
        } else if (c == '[' && !nested) {
            nested = true;
        } else {
            break;
        }
    }
    return data.npos;
}

bool ink_candidate(std::string_view bytes) {
    return bytes.size() >= 512 && bytes.find("/InkList[") != bytes.npos &&
           bytes.find("/Subtype/Ink") != bytes.npos;
}

// Poppler renders an Ink annotation from its appearance (/AP). Its point
// and pen-width arrays are only useful for reconstructing the drawing.
// Keep the entire appearance, even when it contains text. Use Poppler's
// lexer to distinguish actual dictionary entries from strings and comments.
size_t compact_ink(char *data, size_t size) {
    const std::string_view bytes(data, size);
    Lexer lexer(nullptr, new MemStream(data, 0, size, Object(objNull)));
    if (!lexer.getObj().isCmd("<<"))
        return size;

    struct Range {
        size_t start, end;
    };
    std::array<Range, 2> ranges;
    size_t count = 0;
    bool ink = false, appearance = false, points = false;
    int depth = 1;
    while (depth) {
        const Object token = lexer.getObj();
        if (token.isError() || token.isEOF())
            return size;
        if (token.isCmd("<<") || token.isCmd("[")) {
            ++depth;
        } else if (token.isCmd(">>") || token.isCmd("]")) {
            --depth;
        } else if (depth == 1) {
            if (token.isName("AP"))
                appearance = true;
            if (token.isName("Subtype")) {
                if (!lexer.getObj().isName("Ink"))
                    return size;
                ink = true;
            }
            if (!token.isName("InkList") && !token.isName("ReaddleWidthList"))
                continue;
            if (count == ranges.size() || !lexer.getObj().isCmd("["))
                return size;
            const size_t start = lexer.getPos();
            const size_t end = stroke_end(bytes, start);
            if (end == bytes.npos)
                return size;
            points |= token.isName("InkList");
            ranges[count++] = {start, end};
            lexer.setPos(end + 1);
        }
    }
    if (!ink || !appearance || !points || !lexer.getObj().isEOF())
        return size;

    size_t src = 0, dst = 0;
    for (size_t i = 0; i < count; ++i) {
        const auto [start, end] = ranges[i];
        std::memmove(data + dst, data + src, start - src);
        dst += start - src;
        src = end;
    }
    std::memmove(data + dst, data + src, size - src);
    return dst + size - src;
}

#ifdef INKSKIM_BUNDLED_POPPLER
// The bundled engine parses a member of an object stream when Poppler asks
// for it, and passes its bytes through this function first.
const char *compact_ink_member(const char *data, size_t *size) {
    static std::string scratch;
    if (*size > 1024 * 1024 || !ink_candidate({data, *size}))
        return data;
    scratch.assign(data, *size);
    const size_t n = compact_ink(scratch.data(), *size);
    if (n == *size)
        return data;
    *size = n;
    return scratch.data();
}
#else
// An ObjStm starts with pairs of object numbers and relative offsets.
// Check the entire index before touching data. Only compact in memory.
// Offsets only decrease, so each still fits in its original digit field.
size_t compact_ink_objects(char *data, size_t size, const Object &dict) {
    if (size < 32768 || std::string_view(data, size).find("/InkList[") == std::string_view::npos)
        return size;
    const Object &n = dict.dictLookupNF("N");
    const Object &first = dict.dictLookupNF("First");
    constexpr int max_objects = 512;
    if (!n.isInt() || n.getInt() < 1 || n.getInt() > max_objects || !first.isInt() || first.getInt() < 1 ||
        size_t(first.getInt()) >= size)
        return size;

    struct Entry {
        size_t offset;
        char *begin, *end;
    };
    std::array<Entry, max_objects + 1> entries;
    const int count = n.getInt();
    const size_t base = first.getInt();
    char *body = data + base;
    char *cursor = data;
    for (int i = 0; i < 2 * count; ++i) {
        while (cursor < body && scan_space(*cursor))
            ++cursor;
        size_t value;
        const auto result = std::from_chars(cursor, body, value);
        if (result.ec != std::errc{} || result.ptr == body || !scan_space(*result.ptr))
            return size;
        char *next = data + (result.ptr - data);
        if (i % 2) {
            const int index = i / 2;
            if (value >= size - base || (index ? value <= entries[index - 1].offset : value != 0))
                return size;
            entries[index] = {value, cursor, next};
        }
        cursor = next;
    }
    while (cursor < body && scan_space(*cursor))
        ++cursor;
    if (cursor != body)
        return size;

    entries[count].offset = size - base;
    size_t dest = 0;
    for (int i = 0; i < count; ++i) {
        const auto [offset, begin, end] = entries[i];
        const size_t original = entries[i + 1].offset - offset;
        const size_t length =
            ink_candidate({body + offset, original}) ? compact_ink(body + offset, original) : original;
        if (dest != offset) {
            const auto result = std::to_chars(begin, end, dest);
            std::fill(result.ptr, end, ' ');
            std::memmove(body + dest, body + offset, length);
        }
        dest += length;
    }
    return base + dest;
}
#endif
} // namespace
