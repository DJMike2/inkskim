# Changelog

## 0.1.1

- Link to the new [documentation site](https://djmike2.github.io/inkskim/)
  from PyPI and GitHub. Start with a sample PDF, then try folder previews,
  the command line or troubleshooting.
- Report timings and native profiles from the published Linux x64 wheel.
  The Python API and PDF engine are unchanged.

## 0.1.0

First public package. The early development builds used the same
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
- Expose the native [PDF1 protocol](docs/protocol.md)
  through `inkskim-batch`.

### Installation

- Build Windows, macOS and manylinux wheels for x64 and ARM64.
- Read Windows paths as Unicode and keep line endings and byte counts
  consistent across platforms.
- Use built-in image decoders by default. The portable worker needs no
  separate Poppler installation. It includes the standard Chinese,
  Japanese and Korean CID tables from poppler-data 0.4.12. Supply
  additional character maps with `INKSKIM_POPPLER_DATA`.

### Native engine

- Bundle a reduced Poppler 24.02.0 engine with the libdeflate 1.27 decoder.
  Support a [system Poppler build](docs/build.md) with libdeflate or zlib.
- Parse packed objects on demand and reuse fonts and image resources.
  Windows uses positioned reads. Linux and macOS map files by default
  and support `INKSKIM_DISABLE_MMAP=1` for positioned reads.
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
