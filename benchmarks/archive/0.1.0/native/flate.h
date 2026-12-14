// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <Object.h>
#include "ink.h"
#include <Stream.h>
#include <goo/gfile.h>
#ifdef HAVE_LIBDEFLATE
#include <libdeflate.h>
#else
#include <zlib.h>
#endif

#include <algorithm>
#include <array>
#include <memory>

namespace {
// A page may still be in use when Poppler requests a font or an annotation.
// The two outputs must never overlap. Object streams live until PDFDoc closes.
class FlateBuffers {
    static constexpr size_t max_stream = 2 * 1024 * 1024;
    static constexpr size_t object_capacity = 8 * 1024 * 1024;
    std::array<char, 512 * 1024> input;
    std::unique_ptr<char[]> objects;
    size_t used = object_capacity;

    // A font can be requested for type detection, encoding and subsequent
    // pages. Cache the bytes, never a Stream with mutable read position.
    struct Font {
        Goffset start, length;
        const char *data;
        size_t size;
    };
    std::array<Font, 128> fonts;
    size_t font_count = 0;
#ifdef HAVE_LIBDEFLATE
    std::unique_ptr<libdeflate_decompressor, decltype(&libdeflate_free_decompressor)> decoder{
        libdeflate_alloc_decompressor(), libdeflate_free_decompressor};
#endif

    size_t decode(GooFile &file, Goffset start, Goffset length, char *out, size_t capacity) {
        // FileStream normally refills a small buffer repeatedly. Read this
        // validated byte range at its absolute offset in a single call.
        if (start < 0 || length <= 0 || size_t(length) > input.size()
            || file.read(input.data(), int(length), start) != length)
            return 0;
#ifdef HAVE_LIBDEFLATE
        size_t consumed, written;
        if (!decoder || libdeflate_zlib_decompress_ex(decoder.get(), input.data(), length, out, capacity,
                                                      &consumed, &written) != LIBDEFLATE_SUCCESS)
            return 0;
#else
        uLong consumed = length;
        uLongf written = capacity;
        if (uncompress2(reinterpret_cast<Bytef *>(out), &written, reinterpret_cast<Bytef *>(input.data()), &consumed) != Z_OK)
            return 0;
#endif
        return consumed == size_t(length) ? written : 0;
    }

public:
    std::array<char, max_stream> page;

    // Disable object decoding during PDFDoc setup and encryption checks.
    void enable_objects(bool enable) {
        used = enable ? 0 : object_capacity;
        font_count = 0;
    }

    static bool simple_flate(Dict *dict, Goffset length) {
        if (!dict || !dict->lookupNF("Filter").isName("FlateDecode") || dict->hasKey("F")
            || dict->hasKey("DecodeParms") || dict->hasKey("DP"))
            return false;
        const Object &declared = dict->lookupNF("Length");
        return declared.isInt() && declared.getInt() == length;
    }

    size_t unpack_page(GooFile &file, const Object &object) {
        if (!object.isStream() || object.getStream()->getKind() != strFlate)
            return 0;
        Stream *stream = object.getStream();
        BaseStream *raw = stream->getBaseStream();
        if (!raw || raw->getKind() != strFile || raw != stream->getUndecodedStream()
            || !simple_flate(stream->getDict(), raw->getLength()))
            return 0;
        return decode(file, raw->getStart(), raw->getLength(), page.data(), page.size());
    }

    static Stream *expanded(Object &dict, const char *bytes, size_t size) {
        // Poppler will apply the filters remaining in this private dictionary.
        dict.getDict()->remove("Filter");
        dict.dictSet("Length", Object(int(size)));
        return new MemStream(bytes, 0, size, std::move(dict));
    }

    Stream *unpack_objects(GooFile &file, Goffset start, Goffset length, Object &dict) {
        if (used == object_capacity || length < 1024 || size_t(length) > input.size()
            || !dict.isDict() || !simple_flate(dict.getDict(), length))
            return nullptr;
        const bool object_stream = dict.dictLookupNF("Type").isName("ObjStm");
        if (!object_stream) {
            const Object &subtype = dict.dictLookupNF("Subtype");
            if (!dict.getDict()->hasKey("Length1") && !subtype.isName("Type1C")
                && !subtype.isName("CIDFontType0C") && !subtype.isName("OpenType"))
                return nullptr;
            for (size_t i = 0; i < font_count; ++i) {
                const Font &font = fonts[i];
                if (font.start == start && font.length == length)
                    return expanded(dict, font.data, font.size);
            }
        }
        if (!objects)
            objects.reset(new char[object_capacity]);
        char *out = objects.get() + used;
        size_t n = decode(file, start, length, out, std::min(max_stream, object_capacity - used));
        if (!n)
            return nullptr;
        if (object_stream)
            n = compact_ink_objects(out, n, dict);
        else if (font_count < fonts.size())
            fonts[font_count++] = {start, length, out, n};
        used += n;
        return expanded(dict, out, n);
    }
};

// Decode compressed resources only as Poppler requests them.
class ReaderStream final : public FileStream {
    GooFile &file;
    FlateBuffers &buffers;

public:
    ReaderStream(GooFile &file, FlateBuffers &buffers, Goffset pos, Goffset length)
        : FileStream(&file, pos, false, length, Object(objNull)), file(file), buffers(buffers) {}

    Stream *makeSubStream(Goffset start, bool limited, Goffset length, Object &&dict) override {
        if (!limited && dict.isNull())
            return new ReaderStream(file, buffers, start, length);
        if (limited) {
            if (Stream *decoded = buffers.unpack_objects(file, start, length, dict))
                return decoded;
        }
        return FileStream::makeSubStream(start, limited, length, std::move(dict));
    }
};
} // namespace
