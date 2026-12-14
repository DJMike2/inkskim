//========================================================================
// Modified by InkSkim on 2026-12-12 for single-threaded PDF previews.
// Modified by InkSkim on 2026-12-13 to bound compile-time command indexing.
// Object.cc
//
// Copyright 1996-2003 Glyph & Cog, LLC
//
//========================================================================

//========================================================================
//
// Modified under the Poppler project - http://poppler.freedesktop.org
//
// All changes made under the Poppler project to this file are licensed
// under GPL version 2 or later
//
// Copyright (C) 2008, 2010, 2012, 2017, 2019 Albert Astals Cid <aacid@kde.org>
// Copyright (C) 2013 Adrian Johnson <ajohnson@redneon.com>
// Copyright (C) 2018 Adam Reichold <adam.reichold@t-online.de>
// Copyright (C) 2020 Jakub Alba <jakubalba@gmail.com>
//
// To see a description of the changes please see the Changelog file that
// came with your tarball or type make ChangeLog if you are building from git
//
//========================================================================

#include <config.h>

#include <cstddef>
#include "Object.h"
#include <cstring>
#include "Array.h"
#include "Dict.h"
#include "Error.h"
#include "Stream.h"
#include "XRef.h"

//------------------------------------------------------------------------
// Object
//------------------------------------------------------------------------

static const char *objTypeNames[numObjTypes] = { "boolean", "integer", "real", "string", "name", "null", "array", "dictionary", "stream", "ref", "cmd", "error", "eof", "none", "integer64", "hexString", "dead" };

Object Object::copy() const
{
    CHECK_NOT_DEAD;

    Object obj;
    std::memcpy(reinterpret_cast<void *>(&obj), this, sizeof(Object));

    switch (type) {
    case objString:
    case objHexString:
        obj.string = string->copy();
        break;
    case objName:
        obj.cString = copyString(cString);
        break;
    case objCmd:
        if (!interned) {
            obj.cString = copyString(cString);
        }
        break;
    case objArray:
        array->incRef();
        break;
    case objDict:
        dict->incRef();
        break;
    case objStream:
        stream->incRef();
        break;
    default:
        break;
    }

    return obj;
}

Object Object::deepCopy() const
{
    CHECK_NOT_DEAD;

    Object obj;
    std::memcpy(reinterpret_cast<void *>(&obj), this, sizeof(Object));

    switch (type) {
    case objString:
    case objHexString:
        obj.string = string->copy();
        break;
    case objName:
        obj.cString = copyString(cString);
        break;
    case objCmd:
        if (!interned) {
            obj.cString = copyString(cString);
        }
        break;
    case objArray:
        obj.array = array->deepCopy();
        break;
    case objDict:
        obj.dict = dict->deepCopy();
        break;
    case objStream:
        stream->incRef();
        break;
    default:
        break;
    }

    return obj;
}

Object Object::fetch(XRef *xref, int recursion) const
{
    CHECK_NOT_DEAD;

    return (type == objRef && xref) ? xref->fetch(ref, recursion) : copy();
}

// InkSkim: every command the lexer returns in ordinary documents. The
// content operators come first, in the order of Gfx's operator table.
namespace {
constexpr const char *internedCmds[] = {
    "\"", "'", "B", "B*", "BDC", "BI", "BMC", "BT", "BX", "CS", "DP", "Do", "EI", "EMC", "ET", "EX", "F", "G", "ID", "J", "K", "M", "MP", "Q", "RG", "S", "SC", "SCN", "T*",
    "TD", "TJ", "TL", "Tc", "Td", "Tf", "Tj", "Tm", "Tr", "Ts", "Tw", "Tz", "W", "W*", "b", "b*", "c", "cm", "cs", "d", "d0", "d1", "f", "f*", "g", "gs", "h", "i", "j",
    "k", "l", "m", "n", "q", "re", "rg", "ri", "s", "sc", "scn", "sh", "v", "w", "y", "[", "]", "<<", ">>", "R", "obj", "endobj", "stream", "endstream", "xref", "trailer", "startxref",
};
constexpr unsigned internedCount = sizeof(internedCmds) / sizeof(internedCmds[0]);

// Key: the first four bytes and the length. No two table entries share one.
constexpr unsigned cmdKey(const char *s, size_t length)
{
    unsigned key = static_cast<unsigned>(length) << 28;
    for (size_t i = 0; i < length && i < 4; ++i) {
        key ^= static_cast<unsigned>(static_cast<unsigned char>(s[i])) << (7 * i);
    }
    return key;
}

constexpr size_t constLength(const char *s)
{
    size_t n = 0;
    while (s[n]) {
        ++n;
    }
    return n;
}

struct CmdIndex
{
    static constexpr unsigned bits = 9;
    // The multiplier was selected for internedCmds. Verify it in one pass
    // instead of repeating the search on each compiler.
    static constexpr unsigned multiplier = 0x77b24517u;
    unsigned char slots[1u << bits] = {};
    bool unique = true;

    static constexpr unsigned slot(unsigned key) { return (key * multiplier) >> (32 - bits); }

    constexpr CmdIndex()
    {
        for (unsigned i = 0; i < internedCount; ++i) {
            unsigned char &entry = slots[slot(cmdKey(internedCmds[i], constLength(internedCmds[i])))];
            if (entry != 0) {
                unique = false;
            }
            entry = static_cast<unsigned char>(i + 1);
        }
    }
};
constexpr CmdIndex cmdIndex;
static_assert(cmdIndex.unique, "Choose a collision-free multiplier for internedCmds");

struct CmdLengths
{
    unsigned char of[internedCount] = {};

    constexpr CmdLengths()
    {
        for (unsigned i = 0; i < internedCount; ++i) {
            of[i] = static_cast<unsigned char>(constLength(internedCmds[i]));
        }
    }
};
constexpr CmdLengths cmdLengths;
}

unsigned Object::internCmd(const char *s, size_t length)
{
    if (length == 0 || length > 9) {
        return 0;
    }
    const unsigned code = cmdIndex.slots[cmdIndex.slot(cmdKey(s, length))];
    // The length first: the comparison must not read past a shorter entry.
    if (code && cmdLengths.of[code - 1] == length && !memcmp(internedCmds[code - 1], s, length)) {
        return code;
    }
    return 0;
}

const char *Object::internedCmdName(unsigned code)
{
    return internedCmds[code - 1];
}

unsigned Object::internedCmdCount()
{
    return internedCount;
}

void Object::free()
{
    switch (type) {
    case objString:
    case objHexString:

        delete string;
        break;
    case objName:
        gfree(cString);
        break;
    case objCmd:
        if (!interned) {
            gfree(cString);
        }
        break;
    case objArray:
        if (!array->decRef()) {
            delete array;
        }
        break;
    case objDict:
        if (!dict->decRef()) {
            delete dict;
        }
        break;
    case objStream:
        if (!stream->decRef()) {
            delete stream;
        }
        break;
    default:
        break;
    }
    type = objNone;
}

const char *Object::getTypeName() const
{
    return objTypeNames[type];
}

void Object::print(FILE *f) const
{
    int i;

    switch (type) {
    case objBool:
        fprintf(f, "%s", booln ? "true" : "false");
        break;
    case objInt:
        fprintf(f, "%d", intg);
        break;
    case objReal:
        fprintf(f, "%g", real);
        break;
    case objString:
        fprintf(f, "(");
        fwrite(string->c_str(), 1, string->getLength(), f);
        fprintf(f, ")");
        break;
    case objHexString:
        fprintf(f, "<");
        for (i = 0; i < string->getLength(); i++) {
            fprintf(f, "%02x", string->getChar(i) & 0xff);
        }
        fprintf(f, ">");
        break;
    case objName:
        fprintf(f, "/%s", cString);
        break;
    case objNull:
        fprintf(f, "null");
        break;
    case objArray:
        fprintf(f, "[");
        for (i = 0; i < arrayGetLength(); ++i) {
            if (i > 0) {
                fprintf(f, " ");
            }
            const Object &obj = arrayGetNF(i);
            obj.print(f);
        }
        fprintf(f, "]");
        break;
    case objDict:
        fprintf(f, "<<");
        for (i = 0; i < dictGetLength(); ++i) {
            fprintf(f, " /%s ", dictGetKey(i));
            const Object &obj = dictGetValNF(i);
            obj.print(f);
        }
        fprintf(f, " >>");
        break;
    case objStream:
        fprintf(f, "<stream>");
        break;
    case objRef:
        fprintf(f, "%d %d R", ref.num, ref.gen);
        break;
    case objCmd:
        fprintf(f, "%s", cString);
        break;
    case objError:
        fprintf(f, "<error>");
        break;
    case objEOF:
        fprintf(f, "<EOF>");
        break;
    case objNone:
        fprintf(f, "<none>");
        break;
    case objDead:
        fprintf(f, "<dead>");
        break;
    case objInt64:
        fprintf(f, "%lld", int64g);
        break;
    }
}
