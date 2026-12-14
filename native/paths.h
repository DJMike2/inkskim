// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include "fastscan.h"
#include <Lexer.h>
#include <Stream.h>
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
        static constexpr AsciiSet plain(" \r\n\t0123456789-+./CJQSWcefhjlmnqrswGR");
        static constexpr AsciiSet with_state(" \r\n\t0123456789-+./CJQSWcefhjlmnqrswGRg");
        if (commands.empty())
            return false;
        const size_t n = plain.prefix(commands);
        if (n == commands.size())
            return true;
        if (commands[n] != 'g' || !resources)
            return false;
        if (!allow_states.has_value())
            allow_states = simple_states();
        commands.remove_prefix(n + 1);
        return *allow_states && with_state.prefix(commands) == commands.size();
    }
};

// Consume numeric operands before a path operator. A negative result leaves
// the entire run to Poppler, including malformed or unsupported syntax.
int path_operands(std::string_view commands, size_t &pos) {
    int operands = 0;
    while (pos < commands.size()) {
        const char c = commands[pos];
        if ((c < '0' || c > '9') && c != '-' && c != '.')
            break;
        if (c == '-')
            ++pos;
        bool digit = false, decimal = false;
        while (pos < commands.size()) {
            if (commands[pos] >= '0' && commands[pos] <= '9')
                digit = true;
            else if (commands[pos] == '.' && !decimal)
                decimal = true;
            else
                break;
            ++pos;
        }
        if (!digit || ++operands > 6 || pos == commands.size() || !scan_space(commands[pos]))
            return -1;
        while (pos < commands.size() && scan_space(commands[pos]))
            ++pos;
    }
    return operands;
}

// Accept only a run of ordinary line/curve segments after moveto, with an
// optional closepath and an immediate stroke or fill. In particular, leave
// clipping paths, patterns with other operators and partial runs untouched.
struct PaintedPath {
    size_t last_segment = 0;
    size_t end = 0;
};

PaintedPath painted_path(std::string_view commands, size_t pos) {
    size_t last_segment = 0;
    int segments = 0;
    while (pos < commands.size()) {
        const size_t start = pos;
        const int operands = path_operands(commands, pos);
        if (operands < 0 || pos + 1 >= commands.size() || !scan_space(commands[pos + 1]))
            return {};
        const char op = commands[pos++];
        if ((operands == 2 && op == 'l') || (operands == 6 && op == 'c')) {
            last_segment = start;
            ++segments;
        } else if (!operands && segments >= 3) {
            if (op == 'S' || op == 'f')
                return {last_segment, pos + 1};
            if (op == 'h' && pos + 2 < commands.size() && commands[pos + 1] == 'f' &&
                scan_space(commands[pos + 2]))
                return {last_segment, pos + 3};
            return {};
        } else {
            return {};
        }
        while (pos < commands.size() && scan_space(commands[pos]))
            ++pos;
    }
    return {};
}

// Plain TextOutputDev ignores stroke and fill geometry. Keep the moveto,
// final segment (including its endpoint) and paint operator. Poppler lexes
// strings, names, comments and hex data. Stop before any inline image.
size_t compact_paths(char *data, size_t size, Dict *resources) {
    const std::string_view commands(data, size);
    if (size < 64 * 1024 ||
        (find_triple(commands, " l\n") == commands.npos && find_triple(commands, " c ") == commands.npos))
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
        if (pos < keep + 2 || pos >= size || !scan_space(commands[pos - 1]) ||
            commands[pos - 2] != token.getCmd()[0])
            continue;

        size_t from, to, resume;
        if (token.isCmd("q")) {
            // q and Q save and restore the graphics state. Skip only an
            // isolated, non-nested drawing that finishes painting its path.
            const size_t end = find_either(commands, pos, 'q', 'Q');
            if (end - pos < 100 || end + 1 >= size || commands[end] != 'Q' ||
                !scan_space(commands[end - 1]) || !scan_space(commands[end + 1]))
                continue;
            const auto group = commands.substr(pos, end - pos);
            const auto last = group.find_last_not_of(" \t\r\n");
            if (last == group.npos || (group[last] != 'S' && group[last] != 'f') ||
                !drawing.only_paths(group))
                continue;
            from = pos - 2;
            to = resume = end + 1;
        } else {
            const auto path = painted_path(commands, pos);
            if (!path.end)
                continue;
            from = pos;
            to = path.last_segment;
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
