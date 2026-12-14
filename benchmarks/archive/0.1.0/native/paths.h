// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <Lexer.h>
#include <Stream.h>
#include <array>
#include <cstring>
#include <optional>
#include <string_view>

namespace {
class DrawingCheck {
    Dict *resources;
    std::optional<bool> allow_states;

    // A soft mask could invoke another content stream. Check once per page
    // or annotation, and only when a drawing selects a graphics state.
    bool simple_states() const {
        if (!resources)
            return false;
        const Object states = resources->lookup("ExtGState");
        if (!states.isDict())
            return false;
        for (int i = 0; i < states.getDict()->getLength(); ++i) {
            const Object state = states.getDict()->getVal(i);
            if (!state.isDict() || state.getDict()->hasKey("SMask"))
                return false;
        }
        return true;
    }

public:
    explicit DrawingCheck(Dict *resources) : resources(resources) {}

    bool only_paths(std::string_view commands) {
        // Exclude strings, text, marked content, forms and inline images.
        static constexpr auto allowed = [] {
            std::array<bool, 256> table{};
            for (unsigned char ch : std::string_view(" \r\n\t0123456789-+./CJQSWcefhjlmnqrswGR"))
                table[ch] = true;
            return table;
        }();
        for (unsigned char ch : commands) {
            if (allowed[ch])
                continue;
            if (ch != 'g' || !resources)
                return false;
            if (!allow_states.has_value())
                allow_states = simple_states();
            if (!*allow_states)
                return false;
        }
        return !commands.empty();
    }
};

bool path_space(char c) {
    return c == ' ' || c == '\n' || c == '\r' || c == '\t';
}

// Accept only a run of ordinary line/curve segments after moveto, with an
// optional closepath and an immediate stroke or fill. In particular, leave
// clipping paths, patterns with other operators and partial runs untouched.
struct PaintedPath {
    size_t last = 0;
    size_t end = 0;
};

PaintedPath painted_path(std::string_view s, size_t pos) {
    size_t last = 0;
    int segments = 0;
    while (pos < s.size()) {
        const size_t start = pos;
        int operands = 0;
        while (pos < s.size()) {
            const char c = s[pos];
            if ((c < '0' || c > '9') && c != '-' && c != '.')
                break;
            if (c == '-')
                ++pos;
            bool digit = false, decimal = false;
            while (pos < s.size()) {
                if (s[pos] >= '0' && s[pos] <= '9')
                    digit = true;
                else if (s[pos] == '.' && !decimal)
                    decimal = true;
                else
                    break;
                ++pos;
            }
            if (!digit || ++operands > 6 || pos == s.size() || !path_space(s[pos]))
                return {};
            while (pos < s.size() && path_space(s[pos]))
                ++pos;
        }
        if (pos + 1 >= s.size() || !path_space(s[pos + 1]))
            return {};
        const char op = s[pos++];
        if ((operands == 2 && op == 'l') || (operands == 6 && op == 'c')) {
            last = start;
            ++segments;
        } else if (!operands && segments >= 3) {
            if (op == 'S' || op == 'f')
                return {last, pos + 1};
            if (op == 'h' && pos + 2 < s.size() && s[pos + 1] == 'f' && path_space(s[pos + 2]))
                return {last, pos + 3};
            return {};
        } else {
            return {};
        }
        while (pos < s.size() && path_space(s[pos]))
            ++pos;
    }
    return {};
}

// Plain TextOutputDev ignores stroke and fill geometry. Keep the moveto,
// final segment (including its endpoint) and paint operator. Poppler lexes
// strings, names, comments and hex data. Stop before any inline image.
size_t compact_paths(char *data, size_t size, Dict *resources) {
    std::string_view s(data, size);
    if (size < 64 * 1024 || (s.find(" l\n") == s.npos && s.find(" c ") == s.npos))
        return size;

    DrawingCheck drawing(resources);
    Lexer lexer(nullptr, new MemStream(data, 0, size, Object(objNull)));
    size_t keep = 0, dest = 0;
    for (;;) {
        const Object token = lexer.getObj();
        if (token.isEOF() || token.isError() || token.isCmd("BI"))
            break;
        if (!token.isCmd("m") && !token.isCmd("q"))
            continue;
        // The lexer has already read one delimiter into its lookahead.
        const size_t pos = lexer.getPos();
        if (pos < keep + 2 || pos >= size || !path_space(s[pos - 1]) || s[pos - 2] != token.getCmd()[0])
            continue;

        size_t from, to, resume;
        if (token.isCmd("q")) {
            // q and Q save and restore the graphics state. Skip only an
            // isolated, non-nested drawing that finishes painting its path.
            // std::string_view::find_first_of calls memchr for every byte
            // with this standard library. Check both delimiters directly.
            size_t end = pos;
            while (end < size && s[end] != 'q' && s[end] != 'Q')
                ++end;
            if (end - pos < 100 || end + 1 >= size || s[end] != 'Q'
                || !path_space(s[end - 1]) || !path_space(s[end + 1]))
                continue;
            const auto group = s.substr(pos, end - pos);
            const auto last = group.find_last_not_of(" \t\r\n");
            if (last == group.npos || (group[last] != 'S' && group[last] != 'f') || !drawing.only_paths(group))
                continue;
            from = pos - 2;
            to = resume = end + 1;
        } else {
            const auto path = painted_path(s, pos);
            if (!path.end)
                continue;
            from = pos;
            to = path.last;
            resume = path.end;
        }
        std::memmove(data + dest, data + keep, from - keep);
        dest += from - keep;
        keep = to;
        lexer.skipChar();
        lexer.setPos(resume);
    }
    if (!keep)
        return size;
    std::memmove(data + dest, data + keep, size - keep);
    return dest + size - keep;
}
} // namespace
