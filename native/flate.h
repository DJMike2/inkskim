// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <Object.h>
#include "ink.h"
#include <Stream.h>
#include <goo/gfile.h>

#include <algorithm>
#include <array>
#include <memory>
#include <utility>

#ifdef HAVE_LIBDEFLATE
#include <libdeflate.h>
#else
#include <zlib.h>
#endif

namespace {
// Both engines use the same bounded page and annotation checks. Only the
// system Poppler build intercepts object streams and caches resource bytes.
class FlateBuffers {
    static constexpr size_t max_input = 512 * 1024;
    static constexpr size_t max_stream = 2 * 1024 * 1024;
    std::unique_ptr<char[]> input;
#ifdef HAVE_LIBDEFLATE
    std::unique_ptr<libdeflate_decompressor, decltype(&libdeflate_free_decompressor)> decoder{
        libdeflate_alloc_decompressor(), libdeflate_free_decompressor};
#endif

    const char *read_range(GooFile &file, Goffset start, Goffset length) {
        if (start < 0 || length <= 0 || size_t(length) > max_input)
            return nullptr;
#ifdef INKSKIM_BUNDLED_POPPLER
        if (const char *mapped = file.data())
            return start <= file.dataSize() - length ? mapped + start : nullptr;
#endif
        if (!input)
            input.reset(new char[max_input]);
        return file.read(input.get(), int(length), start) == length ? input.get() : nullptr;
    }

    size_t decode(GooFile &file, Goffset start, Goffset length, char *out, size_t capacity) {
        const char *bytes = read_range(file, start, length);
        if (!bytes)
            return 0;
#ifdef HAVE_LIBDEFLATE
        size_t consumed, written;
        if (!decoder || libdeflate_zlib_decompress_ex(decoder.get(), bytes, length, out, capacity, &consumed,
                                                      &written) != LIBDEFLATE_SUCCESS)
            return 0;
#else
        uLong consumed = length;
        uLongf written = capacity;
        if (uncompress2(reinterpret_cast<Bytef *>(out), &written, reinterpret_cast<const Bytef *>(bytes),
                        &consumed) != Z_OK)
            return 0;
#endif
        return consumed == size_t(length) ? written : 0;
    }

    static bool simple_flate(Dict *dict, Goffset length) {
        if (!dict || !dict->lookupNF("Filter").isName("FlateDecode") || dict->hasKey("F") ||
            dict->hasKey("DecodeParms") || dict->hasKey("DP"))
            return false;
        const Object &declared = dict->lookupNF("Length");
        return declared.isInt() && declared.getInt() == length;
    }

  public:
    std::array<char, max_stream> page;

    size_t unpack_page(GooFile &file, const Object &object) {
        if (!object.isStream() || object.getStream()->getKind() != strFlate)
            return 0;
        Stream *stream = object.getStream();
        BaseStream *raw = stream->getBaseStream();
        if (!raw || raw->getKind() != strFile || raw != stream->getUndecodedStream() ||
            !simple_flate(stream->getDict(), raw->getLength()))
            return 0;
        return decode(file, raw->getStart(), raw->getLength(), page.data(), page.size());
    }

#ifndef INKSKIM_BUNDLED_POPPLER
  private:
    // Never overwrite page commands while resolving a nested resource.
    static constexpr size_t object_capacity = 8 * 1024 * 1024;
    std::unique_ptr<char[]> objects;
    size_t used = object_capacity;

    // Fonts and character maps can be requested multiple times. Cache
    // bytes only. A Poppler Stream has a mutable read position.
    struct Resource {
        Goffset start, length;
        const char *data;
        size_t size;
    };
    std::array<Resource, 128> cache;
    size_t cached = 0;

    static Stream *expanded(Object &dict, const char *bytes, size_t size) {
        // The only filter has already been applied to these bytes.
        dict.getDict()->remove("Filter");
        dict.dictSet("Length", Object(int(size)));
        return new MemStream(bytes, 0, size, std::move(dict));
    }

  public:
    // Untyped streams may be page contents until interpretation starts.
    bool reading_resources = false;

    void disable_objects() {
        used = object_capacity;
        cached = 0;
    }

    void enable_objects() {
        used = 0;
        reading_resources = false;
    }

    Stream *unpack_objects(GooFile &file, Goffset start, Goffset length, Object &dict) {
        if (used == object_capacity || length < 32 || size_t(length) > max_input || !dict.isDict() ||
            !simple_flate(dict.getDict(), length))
            return nullptr;
        const Object &type = dict.dictLookupNF("Type");
        const Object &subtype = dict.dictLookupNF("Subtype");
        const bool object_stream = type.isName("ObjStm");
        const bool font = dict.getDict()->hasKey("Length1") || subtype.isName("Type1C") ||
                          subtype.isName("CIDFontType0C") || subtype.isName("OpenType");
        // Small ToUnicode maps typically have neither Type nor Subtype.
        // Cap speculative expansion independently of the main arena.
        const bool small = reading_resources && length <= 4096 && type.isNull() && subtype.isNull() && !font;
        if (!small && !font && !object_stream)
            return nullptr;
        if (!object_stream) {
            for (size_t i = 0; i < cached; ++i) {
                const Resource &entry = cache[i];
                if (entry.start == start && entry.length == length)
                    return expanded(dict, entry.data, entry.size);
            }
        }
        if (!objects)
            objects.reset(new char[object_capacity]);
        char *out = objects.get() + used;
        const size_t limit = small ? 64 * 1024 : max_stream;
        size_t n = decode(file, start, length, out, std::min(limit, object_capacity - used));
        if (!n)
            return nullptr;
        if (object_stream)
            n = compact_ink_objects(out, n, dict);
        else if (cached < cache.size())
            cache[cached++] = {start, length, out, n};
        used += n;
        return expanded(dict, out, n);
    }
#endif
};

#ifndef INKSKIM_BUNDLED_POPPLER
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

BaseStream *open_document(GooFile &file, FlateBuffers &buffers) {
    buffers.disable_objects();
    return new ReaderStream(file, buffers, 0, file.size());
}
#else
BaseStream *open_document(GooFile &file, FlateBuffers &) {
    return new FileStream(&file, 0, false, file.size(), Object(objNull));
}
#endif
} // namespace
