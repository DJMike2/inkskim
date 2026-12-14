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

// SPDX-License-Identifier: GPL-2.0-or-later
// Adapted 2026-12-12 from Poppler 24.02.0 utils/pdftotext.cc. This standalone
// filter accepts a stream of local paths and emits bounded plain text only.

#include <GlobalParams.h>
#include <Gfx.h>
#include <PDFDoc.h>
#include <TextOutputDev.h>
#include "flate.h"
#include "paths.h"

#include <algorithm>
#include <array>
#include <cstdio>
#include <iostream>
#include <memory>
#include <string>
#include <string_view>

namespace {
constexpr size_t text_limit = 36000;
constexpr int pages = 3;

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

void append(void *data, const char *bytes, int size) {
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
void cache_image(Page *page, XRef *xref, std::string_view commands) {
    Dict *resources = page->getResourceDict();
    if (!resources || !resources->hasKey("XObject"))
        return;
    for (int i = 0; i < 8; ++i) {
        const auto pos = commands.find(" Do");
        if (pos == commands.npos)
            return;
        commands.remove_prefix(pos + 3);
    }
    const Object objects = resources->lookup("XObject");
    if (!objects.isDict() || objects.getDict()->getLength() != 1
        || !objects.getDict()->getValNF(0).isRef())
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

bool extract(const std::string &path, FlateBuffers &buffers, std::string &text, bool &paths_only) {
    auto file = GooFile::open(path);
    if (!file)
        return false;
    buffers.enable_objects(false);
    PDFDoc doc(new ReaderStream(*file, buffers, 0, file->size()));
    // Leave password and permission handling to the installed tool.
    if (!doc.isOk() || doc.isEncrypted() || doc.getNumPages() < 1)
        return false;
    buffers.enable_objects(true);
    omit_output_profile(doc.getXRef());
    PageStreams streams{*file, buffers};
    TextOutputDev output(append, &text, false, 0, false);
    output.setTextPageBreaks(false);
    for (int i = 1; i <= std::min(pages, doc.getNumPages()) && text.size() < text_limit; ++i) {
        buffers.reading_resources = false;
        Page *page = doc.getPage(i);
        if (!page)
            return false;
        if (page->getAnnotsObject().isNull()) {
            const auto commands = streams.unpack(page->getContents());
            if (DrawingCheck(nullptr).only_paths(commands))
                continue;
            // Reuse the expanded page when invoking Poppler for mixed content.
            if (!commands.empty()) {
                paths_only = false;
                const size_t n = compact_paths(buffers.page.data(), commands.size(), page->getResourceDict());
                cache_image(page, doc.getXRef(), commands.substr(0, n));
                Object contents(static_cast<Stream *>(new MemStream(commands.data(), 0, n, Object(objNull))));
                buffers.reading_resources = true;
                std::unique_ptr<Gfx> gfx(page->createGfx(&output, 72, 72, 0, true, false, -1, -1, -1, -1, false, nullptr, nullptr));
                gfx->saveState();
                gfx->display(&contents);
                gfx->restoreState();
                continue;
            }
        }
        paths_only = false;
        Dict *resources = page->getResourceDict();
        const bool inherits_states = resources && resources->hasKey("ExtGState");
        buffers.reading_resources = true;
        doc.displayPage(&output, i, 72, 72, 0, true, false, false, nullptr, nullptr,
                        inherits_states ? nullptr : include_annotation, &streams);
    }
    return true;
}
}  // namespace

int main() {
    globalParams = std::make_unique<GlobalParams>();
    globalParams->setErrQuiet(true);
    std::unique_ptr<FlateBuffers> buffers(new FlateBuffers);
    std::string path;
    while (std::getline(std::cin, path, '\0')) {
        std::string text;
        bool paths_only = true;
        if (path.empty() || path.front() != '/' || !extract(path, *buffers, text, paths_only))
            std::puts("PDF1 error");
        else if (paths_only)
            std::puts("PDF1 paths");
        else {
            std::printf("PDF1 %zu\n", text.size());
            std::fwrite(text.data(), 1, text.size(), stdout);
        }
        if (std::fflush(stdout) != 0)
            return 1;
    }
}
