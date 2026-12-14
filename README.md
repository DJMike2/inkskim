# InkSkim

InkSkim reads the first three pages of a PDF and returns up to 36,000 UTF-8
bytes of text. It includes a Python API, a command-line tool and a C++ worker
that stays open across files in a batch.

```python
import inkskim

print(inkskim.read("paper.pdf"))
```

## Install

Use **Python 3.10+** on Windows, macOS or Linux. The wheels include the
C++ reader and PDF engine. No compiler, separate Poppler installation or
Python runtime dependencies are needed for native previews.

| Platform | Wheel architectures |
| --- | --- |
| Windows | x64, ARM64 |
| macOS 11+ | Intel, Apple silicon |
| Linux with glibc 2.28+ | x86-64, ARM64 |

Once the release is on PyPI, install with

```sh
python -m pip install inkskim
```

For a pre-release build, download the matching wheel from
[GitHub Actions](https://github.com/DJMike2/inkskim/actions/workflows/wheels.yml),
unzip the artifact and run `python -m pip install path/to/file.whl`.
To build from a checkout, see the [build guide](https://github.com/DJMike2/inkskim/blob/main/docs/build.md).

## Read a folder

```python
from pathlib import Path
import inkskim

paths = sorted(Path("papers").glob("*.pdf"))
for item in inkskim.read_batch(paths, workers=4):
    if item.preview is None:
        print(item.path, item.error)
        continue
    if item.preview.has_warnings:
        print(item.path, "Check this preview for missing text")
    print(item.path, item.preview.text[:100])
```

- `read_batch` returns one result per input in order, including failures.
- `read_many` returns a list of strings and raises the first file error.
- `Reader.extract_many` streams results and lets you reuse workers across batches.

One worker is the default. Set `workers` to any positive integer to process
multiple files concurrently. Each active worker uses a separate process.
A single PDF stays on one worker.

## Command line

```sh
inkskim paper.pdf
inkskim --workers 4 --json paper.pdf notes.pdf
inkskim --no-fallback --timeout 8 paper.pdf
```

Plain output separates previews with a form feed. JSON mode writes one
record per input, including failures. Other languages can use the
[PDF1 protocol](https://github.com/DJMike2/inkskim/blob/main/docs/api.md#pdf1-wire-protocol) through `inkskim-batch`.

## Performance

The **Linux x64 wheel** matched all **97 PDFs** in a private test
collection, up to the 36,000-byte cap. The reference was
`pdftotext -f 1 -l 3 -nopgbrk`. Each row shows the median of 16 batches
on an Intel Core i7-14700HX running Ubuntu 24.04. These timings predate
the built-in character tables. The updated worker matched all 97 previews
with and without system maps.

| Workers | 97 PDFs | Sampled peak memory |
| ---: | ---: | ---: |
| 1 | 910 ms | 32.5 MiB |
| 2 | 516 ms | 40.8 MiB |
| 4 | 324 ms | 49.1 MiB |
| 8 | 230 ms | 62.4 MiB |

Eight workers gave **3.95×** the throughput of one on this collection.
Other machines, operating systems and PDFs can give different results.
The [parallel benchmark](https://github.com/DJMike2/inkskim/blob/main/benchmarks/parallel.md)
includes the previous package, CPU costs and instructions for testing your own files.

[Eight-reader comparison](https://github.com/DJMike2/inkskim/blob/main/benchmarks/competition.md) ·
[Native profiling](https://github.com/DJMike2/inkskim/blob/main/benchmarks/bundled.md) ·
[Benchmark history](https://github.com/DJMike2/inkskim/blob/main/benchmarks/README.md)

## Limits

- InkSkim extracts embedded text. It skips visual styling, images and
  drawing geometry. There is no OCR, so scans may return empty text.
- The client can retry rejected PDFs with the system `pdftotext`.
  Set `fallback=False` to require the bundled worker. A preview with
  `has_warnings=True` may be incomplete.
- The worker includes four common Chinese, Japanese and Korean character
  tables. Some fonts need additional CMaps. For those, point
  `INKSKIM_POPPLER_DATA` at a Poppler data directory.
- Use completed files. On Linux and macOS, a file that shrinks while
  mapped can terminate the worker. Set `INKSKIM_DISABLE_MMAP=1` to use
  positioned reads. Windows already uses them.
  Concurrent edits can still produce incomplete text.
- Files open read-only. The worker runs with the caller's permissions
  and has no built-in sandbox.

See the [API reference](https://github.com/DJMike2/inkskim/blob/main/docs/api.md) for recovery and timeout behavior
and the [engine guide](https://github.com/DJMike2/inkskim/blob/main/docs/engine.md) for implementation details.

## License

The bundled work is available under [GPL v2](https://github.com/DJMike2/inkskim/blob/main/LICENSE) or
[GPL v3](https://github.com/DJMike2/inkskim/blob/main/native/poppler/COPYING3) and includes MIT-licensed components.
Keep the [notices](https://github.com/DJMike2/inkskim/blob/main/NOTICE.md) and provide matching source when distributing
a build. See the [release checklist](https://github.com/DJMike2/inkskim/blob/main/docs/build.md#release-checks).
