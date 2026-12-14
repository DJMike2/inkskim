# InkSkim

InkSkim reads the first three pages of a PDF and returns up to 36,000 UTF-8
bytes of text. It includes a Python API, a command-line tool and a C++ worker
that stays open across files in a batch.

```python
import inkskim

print(inkskim.read("paper.pdf"))
```

## Install

InkSkim requires Linux and Python 3.10 or newer. The source package builds
the native worker locally. On Ubuntu 24.04, install the build dependencies
and the optional `pdftotext` fallback first.

```sh
sudo apt-get install build-essential cmake python3-venv poppler-utils \
  libjpeg-dev libopenjp2-7-dev liblcms2-dev libfontconfig-dev libfreetype-dev zlib1g-dev
python3 -m venv .venv
. .venv/bin/activate
```

From a checkout of this repository, run

```sh
CMAKE_BUILD_PARALLEL_LEVEL=2 python -m pip install .
inkskim tests/fixtures/plain.pdf
```

The default build passed the test suite on Ubuntu 24.04 x86-64 with CPython
3.10 through 3.14. See the [build guide](https://github.com/DJMike2/inkskim/blob/main/docs/build.md) for alternative
builds, local headers and shared library requirements.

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
inkskim --workers 4 --json papers/*.pdf
inkskim --no-fallback --timeout 8 paper.pdf
```

Plain output separates previews with a form feed. JSON mode writes one
record per input, including failures. Other languages can use the
[PDF1 protocol](https://github.com/DJMike2/inkskim/blob/main/docs/api.md#pdf1-wire-protocol) through `inkskim-batch`.

## Performance

All **97 previews** in a private test collection matched the first
36,000 bytes from `pdftotext -f 1 -l 3 -nopgbrk`. The Python API took
the following median times over 16 batches per setting.

| Workers | 97 PDFs | Sampled peak memory |
| ---: | ---: | ---: |
| 1 | 841 ms | 30.8 MiB |
| 2 | 494 ms | 42.7 MiB |
| 4 | 309 ms | 51.7 MiB |
| 8 | 227 ms | 64.6 MiB |

Eight workers gave **3.7×** the throughput of one on this workload.
Timings varied between sessions. The [parallel benchmark](https://github.com/DJMike2/inkskim/blob/main/benchmarks/parallel.md)
includes all samples, CPU costs and instructions for testing your own files.

[Eight-reader comparison](https://github.com/DJMike2/inkskim/blob/main/benchmarks/competition.md) ·
[Native profiling](https://github.com/DJMike2/inkskim/blob/main/benchmarks/bundled.md) ·
[Benchmark history](https://github.com/DJMike2/inkskim/blob/main/benchmarks/README.md)

## Limits

- InkSkim extracts embedded text. It skips visual styling, images and
  drawing geometry. There is no OCR, so scans may return empty text.
- The client can retry rejected PDFs with the system `pdftotext`.
  Set `fallback=False` to require the bundled worker. A preview with
  `has_warnings=True` may be incomplete.
- Use completed files. A file that shrinks while mapped can terminate
  the worker. Set `INKSKIM_DISABLE_MMAP=1` to use offset reads.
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
