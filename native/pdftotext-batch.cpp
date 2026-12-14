//========================================================================
//
// pdftotext.cc
//
// Copyright 1997-2003 Glyph & Cog, LLC
//
// Modified for Debian by Hamish Moffatt, 22 May 2002.
//
//========================================================================

//========================================================================
//
// Modified under the Poppler project - http://poppler.freedesktop.org
//
// All changes made under the Poppler project to this file are licensed
// under GPL version 2 or later
//
// Copyright (C) 2006 Dominic Lachowicz <cinamod@hotmail.com>
// Copyright (C) 2007-2008, 2010, 2011, 2017-2022 Albert Astals Cid <aacid@kde.org>
// Copyright (C) 2009 Jan Jockusch <jan@jockusch.de>
// Copyright (C) 2010, 2013 Hib Eris <hib@hiberis.nl>
// Copyright (C) 2010 Kenneth Berland <ken@hero.com>
// Copyright (C) 2011 Tom Gleason <tom@buildadam.com>
// Copyright (C) 2011 Steven Murdoch <Steven.Murdoch@cl.cam.ac.uk>
// Copyright (C) 2013 Yury G. Kudryashov <urkud.urkud@gmail.com>
// Copyright (C) 2013 Suzuki Toshiya <mpsuzuki@hiroshima-u.ac.jp>
// Copyright (C) 2015 Jeremy Echols <jechols@uoregon.edu>
// Copyright (C) 2017 Adrian Johnson <ajohnson@redneon.com>
// Copyright (C) 2018 Klarälvdalens Datakonsult AB, a KDAB Group company, <info@kdab.com>. Work sponsored by the LiMux project of the city of Munich
// Copyright (C) 2018 Adam Reichold <adam.reichold@t-online.de>
// Copyright (C) 2018 Sanchit Anand <sanxchit@gmail.com>
// Copyright (C) 2019 Dan Shea <dan.shea@logical-innovations.com>
// Copyright (C) 2019, 2021 Oliver Sander <oliver.sander@tu-dresden.de>
// Copyright (C) 2021 William Bader <williambader@hotmail.com>
// Copyright (C) 2022 kVdNi <kVdNi@waqa.eu>
//
// To see a description of the changes please see the Changelog file that
// came with your tarball or type make ChangeLog if you are building from git
//
//========================================================================

// SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only
// Adapted 2026-12-12 from Poppler 24.02.0 utils/pdftotext.cc. This standalone
// filter accepts local paths and emits bounded previews. InkSkim added
// optional diagnostic flags on 2026-12-13.

#include <Error.h>
#include <GlobalParams.h>
#include <Gfx.h>
#include <PDFDoc.h>
#include <TextOutputDev.h>
#include "flate.h"
#include "paths.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#ifdef _WIN32
#include <fcntl.h>
#include <filesystem>
#include <io.h>
#endif
#include <iostream>
#include <memory>
#include <string>
#include <string_view>

// native/alloc.cpp
void inkskim_release_memory(size_t keep);

namespace {
constexpr size_t text_limit = 36000;
constexpr int page_limit = 3;
// Target reserve for free slabs and glibc heap trimming. Live objects,
// decoder buffers and shared libraries have separate lifetimes.
constexpr size_t memory_reserve = 1024 * 1024;

// Requests run serially. One diagnostic is enough to flag a preview.
// Leave Poppler quiet for the rest of a damaged document.
bool warned = false;
void note_warning(ErrorCategory, Goffset, const char *) {
    warned = true;
    setErrorCallback(nullptr);
}

struct PageStreams {
    GooFile &file;
    FlateBuffers &buffers;

    std::string_view unpack(const Object &object) {
        const size_t n = buffers.unpack_page(file, object);
        return {buffers.page.data(), n};
    }
};

bool include_annotation(Annot *annotation, void *data) {
    if (annotation->getType() != Annot::typeInk)
        return true;
    const Object appearance = annotation->getAppearance();
    const auto commands = static_cast<PageStreams *>(data)->unpack(appearance);
    if (commands.empty())
        return true;
    const Object resources = appearance.streamGetDict()->lookup("Resources");
    return !DrawingCheck(resources.isDict() ? resources.getDict() : nullptr).only_paths(commands);
}

void append_text(void *data, const char *bytes, int size) {
    auto &text = *static_cast<std::string *>(data);
    if (size > 0)
        text.append(bytes, std::min(text_limit - text.size(), size_t(size)));
}

// Gfx otherwise rebuilds ICC display transforms on every page. Plain text
// uses no display colors. This catalog copy lives only in this PDFDoc.
void omit_output_profile(XRef *xref) {
    const Object catalog = xref->getCatalog();
    if (!catalog.isDict() || !catalog.getDict()->hasKey("OutputIntents"))
        return;
    Object copy(catalog.getDict()->copy(xref));
    copy.getDict()->remove("OutputIntents");
    xref->setModifiedObject(&copy, xref->getRoot());
}

// Gfx resolves an indirect XObject on every Do, even for an image
// whose pixels TextOutputDev never reads. Only consider pages with a
// single XObject and repeated calls. A false match in a string can cost
// a lookup but cannot remove commands or replace a form carrying text.
void cache_image(Page *page, Dict *resources, XRef *xref, std::string_view commands) {
    if (!resources || !resources->hasKey("XObject"))
        return;
    constexpr int min_image_calls = 8;
    for (int i = 0; i < min_image_calls; ++i) {
        const auto pos = find_triple(commands, " Do");
        if (pos == commands.npos)
            return;
        commands.remove_prefix(pos + 3);
    }
    const Object objects = resources->lookup("XObject");
    if (!objects.isDict() || objects.getDict()->getLength() != 1 || !objects.getDict()->getValNF(0).isRef())
        return;
    Object image = objects.getDict()->getVal(0);
    if (!image.isStream() || !image.streamGetDict()->lookupNF("Subtype").isName("Image"))
        return;

    // Replace only the page's private resource dictionary.
    // Other pages and all other references retain normal XRef behavior.
    Object local(objects.getDict()->copy(xref));
    local.dictSet(objects.getDict()->getKey(0), std::move(image));
    Object copy(resources->copy(xref));
    copy.dictSet("XObject", std::move(local));
    *page->getResourceDictObject() = std::move(copy);
}

// Display the already decoded stream so Poppler need not inflate it a second time.
void display_expanded(Page &page, TextOutputDev &output, std::string_view commands) {
    Object contents(
        static_cast<Stream *>(new MemStream(commands.data(), 0, commands.size(), Object(objNull))));
    std::unique_ptr<Gfx> gfx(
        page.createGfx(&output, 72, 72, 0, true, false, -1, -1, -1, -1, false, nullptr, nullptr));
    gfx->saveState();
    gfx->display(&contents);
    gfx->restoreState();
}

bool extract(const std::string &path, FlateBuffers &buffers, std::string &text, bool &paths_only) {
#ifdef _WIN32
    // PDF1 uses UTF-8 on Windows. Avoid the active ANSI code page.
    const int length = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path.c_str(), -1, nullptr, 0);
    if (length <= 1)
        return false;
    std::wstring wide(length, L'\0');
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path.c_str(), -1, wide.data(), length))
        return false;
    wide.pop_back();
    if (!std::filesystem::path(wide).is_absolute())
        return false;
    auto file = GooFile::open(wide.c_str());
#else
    if (path.empty() || path.front() != '/')
        return false;
    auto file = GooFile::open(path);
#endif
    if (!file)
        return false;
    PDFDoc doc(open_document(*file, buffers));
    // Leave password and permission handling to the installed tool.
    if (!doc.isOk() || doc.isEncrypted())
        return false;
    const int last_page = std::min(page_limit, doc.getNumPages());
    if (last_page < 1)
        return false;
#ifndef INKSKIM_BUNDLED_POPPLER
    buffers.enable_objects();
#endif
    omit_output_profile(doc.getXRef());
    PageStreams streams{*file, buffers};
    TextOutputDev output(append_text, &text, false, 0, false);
    output.setTextEOL(eolUnix);
    output.setTextPageBreaks(false);
    for (int i = 1; i <= last_page && text.size() < text_limit; ++i) {
#ifndef INKSKIM_BUNDLED_POPPLER
        buffers.reading_resources = false;
#endif
        Page *page = doc.getPage(i);
        if (!page)
            return false;

        std::string_view commands;
        if (page->getAnnotsObject().isNull()) {
            commands = streams.unpack(page->getContents());
            if (DrawingCheck(nullptr).only_paths(commands))
                continue;
        }

        paths_only = false;
        Dict *resources = page->getResourceDict();
        const bool expanded = !commands.empty();
        if (expanded) {
            const size_t compacted_size = compact_paths(buffers.page.data(), commands.size(), resources);
            commands = commands.substr(0, compacted_size);
            cache_image(page, resources, doc.getXRef(), commands);
        }
#ifndef INKSKIM_BUNDLED_POPPLER
        buffers.reading_resources = true;
#endif
        if (expanded) {
            display_expanded(*page, output, commands);
        } else {
            const bool inherits_states = resources && resources->hasKey("ExtGState");
            doc.displayPage(&output, i, 72, 72, 0, true, false, false, nullptr, nullptr,
                            inherits_states ? nullptr : include_annotation, &streams);
        }
    }
    return true;
}
} // namespace

int main(int argc, char **argv) {
#ifdef _WIN32
    // Keep byte counts and NUL-framed requests independent of CRT text translation.
    if (_setmode(_fileno(stdin), _O_BINARY) < 0 || _setmode(_fileno(stdout), _O_BINARY) < 0)
        return 1;
#endif
    const bool diagnostics = argc == 2 && std::string_view(argv[1]) == "--diagnostics";
    globalParams = std::make_unique<GlobalParams>(std::getenv("INKSKIM_POPPLER_DATA"));
    globalParams->setErrQuiet(true);
#ifdef INKSKIM_BUNDLED_POPPLER
    XRef::setObjectStreamMemberFilter(compact_ink_member);
#endif
    std::unique_ptr<FlateBuffers> buffers(new FlateBuffers);
    std::string path;
    while (std::getline(std::cin, path, '\0')) {
        if (diagnostics) {
            warned = false;
            setErrorCallback(note_warning);
        }
        std::string text;
        bool paths_only = true;
        if (!extract(path, *buffers, text, paths_only))
            std::puts("PDF1 error");
        else if (paths_only)
            std::puts(warned ? "PDF1 warn paths" : "PDF1 paths");
        else {
            std::printf(warned ? "PDF1 warn %zu\n" : "PDF1 %zu\n", text.size());
            std::fwrite(text.data(), 1, text.size(), stdout);
        }
        if (std::fflush(stdout) != 0)
            return 1;
#ifdef INKSKIM_BUNDLED_POPPLER
        FlateStream::trimBuffers();
#endif
        inkskim_release_memory(memory_reserve);
    }
}
