# Changelog

## 0.1.0

First public source package. The early development builds used the same
version number. The [benchmark reports](benchmarks/README.md) distinguish
them by source and executable fingerprints.

### Preview reader

- Extract the first three pages and up to 36,000 bytes of UTF-8 text.
- Read one file, collect ordered batch results, or stream previews through
  a reusable Python reader. The CLI supports text and JSON output.
- Process one PDF at a time by default. Set `workers`, `--workers` or
  `--threads` for parallel batches.
- Report parser warnings and drawing-only pages. Recover from worker
  failures and optionally fall back to the system `pdftotext`.
- Expose the native [PDF1 protocol](docs/api.md#pdf1-wire-protocol)
  through `inkskim-batch`.

### Native engine

- Bundle a reduced Poppler 24.02.0 engine with the libdeflate 1.27 decoder.
  Support a [system Poppler build](docs/build.md) with libdeflate or zlib.
- Read mapped files, parse packed objects on demand and reuse fonts and
  image resources within a document. Use `INKSKIM_DISABLE_MMAP=1` for
  positioned reads.
- Accelerate drawing and ink scans with AVX2 on supported CPUs. Retain
  scalar implementations for other processors.
- Limit fast stream expansion and release unused allocator slabs between
  documents.

### Verification

- Compare preview bytes with `pdftotext` on completed and damaged inputs.
  Include generated PDF fixtures and native sanitizer checks.
- Record [parallel timings](benchmarks/parallel.md) and an
  [eight-reader comparison](benchmarks/competition.md).
- Check distribution contents, source files, upstream notices and license
  metadata before release.
