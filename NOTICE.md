# Licenses and attribution

## What ships

| Component | Source | Terms |
| --- | --- | --- |
| Python API, CLI, build helpers and original worker additions | InkSkim files with SPDX headers | GPL-2.0-or-later where marked |
| PDF worker and Poppler subset | [Ubuntu Poppler 24.02.0-1ubuntu9.11](https://launchpad.net/ubuntu/+source/poppler/24.02.0-1ubuntu9.11) | [GPL v2](LICENSE) or [GPL v3](native/poppler/COPYING3) for the combined work |
| CID-to-Unicode tables | [poppler-data 0.4.12](https://poppler.freedesktop.org/poppler-data-0.4.12.tar.gz), Glyph & Cog, LLC | [Upstream notice](native/poppler-data/COPYING), GPL v2 or v3 |
| Xpdf material in Poppler | Glyph & Cog, LLC and contributors | [Versions 2 or 3](native/poppler/README-XPDF) |
| UTF-8 decoder in `UTF.cc` | [Bjoern Hoehrmann](https://bjoern.hoehrmann.de/utf-8/decoder/dfa/) | [MIT notice](licenses/UTF8-MIT.txt) |
| [libdeflate 1.27](https://github.com/ebiggers/libdeflate/tree/v1.27) subset | Eric Biggers and Google LLC | [MIT](native/deflate/COPYING) and [file notices](licenses/libdeflate-files.txt) |

The distribution declares `(GPL-2.0-only OR GPL-3.0-only) AND MIT`.
The GPL choice for the whole distribution respects the Xpdf limitation.
Individual contributions retain their own notices and grants. No warranty
is provided. See the license texts for the full conditions.

## Origin

The preview command began as a separately licensed helper in a file
organizer. On December 12, 2026, it was adapted from Poppler’s
[`utils/pdftotext.cc`](https://skia.googlesource.com/third_party/poppler/+/refs/tags/poppler-24.02.0/utils/pdftotext.cc).
The [worker](native/pdftotext-batch.cpp) retains the Glyph & Cog, Debian
and Poppler contributor notices.

InkSkim ships the helper, its own tests and aggregate measurements.
The original application, private PDFs and comparison libraries are
excluded from this package.

## Changes to third-party code

- **Poppler** — December 12–14, 2026. The [source list](native/poppler/sources.txt)
  is selected by the [build configuration](native/CMakeLists.txt). The engine
  uses single-threaded lifetimes, mapped reads, buffered token parsing,
  lazy object decoding, font reuse and text-only drawing shortcuts.
  It also makes array size checks explicit for annotations and object
  streams and uses an unsigned table count. The portable build selects
  Poppler’s built-in JPEG and JPEG 2000 decoders, including the original
  `JPXStream.cc` and `JPXStream.h` from the same source package. It omits
  color management, form font embedding and zlib output compression.
  Changed files carry individual notices. See the
  [engine guide](docs/engine.md) and [Ubuntu copyright record](licenses/Poppler-ubuntu.txt).
- **poppler-data** — December 14, 2026. The four original `cidToUnicode`
  files are included unchanged. CMake converts them to lookup tables.
  The bundled engine consults them when a collection has no installed
  mapping. Other files from poppler-data are excluded except its notice.
- **libdeflate** — December 12–13, 2026. The [decoder](native/deflate/README.md)
  adds incremental DEFLATE decoding. The private header lists only the
  interfaces included in this build.
- **Historical sources** — The [archive](benchmarks/archive/README.md)
  preserves two worker snapshots and six experiments. Patches retain the
  terms of the sources they modify. The snapshots predate the correction
  to the combined license expression. No experimental shared library ships.

The default build links the two subsets into the worker. The optional
system build uses the installed Poppler and libdeflate or zlib. The
[build guide](docs/build.md) lists external system dependencies.
Their separate licenses apply if those libraries are redistributed.

## Redistributing a build

1. Keep the copyright, change and license notices with the package.
2. For online downloads, offer the matching source archive beside the
   wheel with equivalent access. Include the build scripts and any changes
   you make. An upstream URL alone will omit InkSkim’s changes.
3. Use the [release checks](docs/build.md#release-checks) to verify the
   source, wheel and notices together. Retain both artifacts for every
   version you distribute.

See the distribution requirements in [GPL v2, sections 1–3](https://spdx.org/licenses/GPL-2.0-only.html)
and [GPL v3, sections 4–6](https://spdx.org/licenses/GPL-3.0-only.html).
