# Reading PDFs

[Python](#public-interface) · [Batch results](#batch-results) · [Warnings](#preview-fields) · [CLI](#command-line) · [PDF1](#pdf1-wire-protocol)

**3 pages · 36,000 UTF-8 bytes · 12 seconds per file · 1 worker by default**

## Public interface

```python
import inkskim

text = inkskim.read("invoice.pdf")
for item in inkskim.read_batch(["invoice.pdf", "report.pdf"]):
    if item.preview is None:
        print(item.path, item.error)
        continue
    print(item.path, item.preview.backend, item.preview.text[:100])
```

| Call | Returns | File errors |
| --- | --- | --- |
| `read(path)` | One string | Raises |
| `read_many(paths)` | Ordered list of strings | Stops at first error |
| `read_batch(paths)` | Ordered list of `BatchResult` | Keeps going |
| `reader.read(path)` | One string | Raises |
| `reader.extract(path)` | One `Preview` | Raises |
| `reader.extract_many(paths)` | Iterator of `BatchResult` | Keeps going |

The three module functions and `Reader` take keyword options
`timeout=12` and `fallback=True`. The timeout must be positive and finite.
Use `fallback=False` to require the native worker.

`read_batch`, `read_many` and the `Reader` constructor also accept
`workers=1`. The single-file function `read` always uses one worker.

Pass a string or a path-like object returning a string. The client resolves
relative paths from the current directory and accepts regular files regardless
of extension. Spaces, newlines and Unicode are supported.

## Batch results

Each `BatchResult` keeps the original `path`. Order and duplicates are
preserved. Empty input starts no worker.

| Outcome | `preview` | `error` |
| --- | --- | --- |
| Text, drawing or empty page | `Preview` | `None` |
| Unreadable file, timeout or invalid path | `None` | Message string |

Per-file `PDFError`, `OSError` and `ValueError` become failures.
Invalid options, generator errors and interrupts propagate. A single string
or path passed in place of an iterable raises `TypeError`.

### Parallel batches

```python
import inkskim

files = ["first.pdf", "second.pdf", "third.pdf"]
results = inkskim.read_batch(files, workers=3)
texts = inkskim.read_many(files, workers=2, fallback=False)
```

- Use any positive integer. Zero, negatives, booleans and non-integers
  raise `ValueError`. There is no fixed ceiling or CPU-count clamp.
- One worker handles files sequentially. Larger counts set a maximum.
  Threads and native processes start on demand. A single document is
  never split across workers.
- On Windows each process has one Python helper thread for pipe I/O.
  This lets the caller stop a stalled child when the deadline expires.
  The number of PDFs processed concurrently still follows `workers`.
- Each worker owns a native process and its own restart and fallback
  state. A failure in one worker leaves the others available.
- The timeout applies separately to each file once its worker begins
  extraction. Waiting in the queue or behind an earlier result can add
  to the elapsed time seen by the caller.
- Results and errors follow input order. Some later files can already
  be in progress when `read_many` raises or a caller stops consuming results.
  Closing the reader cancels queued requests and waits for running ones.

Larger counts consume more CPU, memory, processes and file descriptors.
System limits still apply. If thread creation fails, reduce `workers`.
See [measurements for 1, 2, 4 and 8 workers](../benchmarks/parallel.md).

### Large folders

```python
from pathlib import Path

import inkskim

with inkskim.Reader(timeout=8, workers=4) as reader:
    for item in reader.extract_many(Path("papers").glob("*.pdf")):
        if item.preview is None:
            print(item.path, item.error)
        elif item.preview.has_warnings:
            print(item.path, "Review the recovered text")
        else:
            print(item.path, len(item.preview.data))
```

- Consume the iterator inside the context. A parallel reader can read
  ahead by up to twice the worker count for a generator and eight times
  the count for a list or tuple. Only the caller advances the input iterator.
- Use one caller and one active batch per `Reader`. The reader manages
  concurrency internally and reuses workers across batches. Change
  `reader.timeout` or `reader.fallback` between batches to apply the new
  settings to all subsequent requests.
- Exiting the context reaps the workers, including after an early break.
  Calling `close()` again is safe. Reusing a closed reader raises `ValueError`.

## Preview fields

| Field | Meaning |
| --- | --- |
| `data` | Up to `MAX_BYTES` (36,000) bytes including trailing whitespace |
| `text` | UTF-8 decoding with U+FFFD for invalid bytes or a partial final character |
| `drawings_only` | All sampled pages passed a strict check for vector drawings |
| `backend` | Successful reader, either `"inkskim"` or `"pdftotext"` |
| `has_warnings` | Native diagnostic or nonempty stderr from a successful fallback |

**A warning warrants a look.** The engine may have skipped a damaged
page while retaining other text. A warning can also accompany a correct
preview. Some omissions produce no diagnostic.

Native previews use UTF-8 and LF line endings on every platform.
The bundled worker includes CID-to-Unicode tables for Adobe-CNS1,
Adobe-GB1, Adobe-Japan1 and Adobe-Korea1. Installed tables take precedence.
For other encodings, set `INKSKIM_POPPLER_DATA` to a Poppler data directory
containing `cMap` and `cidToUnicode` before starting a worker. Missing
CMaps can leave text incomplete.

The client preserves text formatting. The limit covers the first
`MAX_PAGES` (3) pages together. Text after page three is always omitted.

Blank pages, raster scans and drawings can all return empty text.
A false `drawings_only` value is inconclusive. InkSkim does not run OCR.
Applications that need text from scans can use an empty result to trigger OCR.

## Files that can change

Wait for downloads to finish. Windows uses positioned reads. On Linux
and macOS the bundled worker maps regular files by default.
Shrinking a mapped PDF during extraction can terminate the worker.

```sh
INKSKIM_DISABLE_MMAP=1 inkskim --json incoming.pdf
```

Set the variable before starting a worker. Any value, including `0` or
an empty string, enables positioned reads. Unset it to restore mapping.

The reader switches replacement workers to positioned reads after
`SIGBUS`. This setting is local to that reader. Neither mode guarantees
a consistent snapshot during edits. Downloads in progress are not detected.

## Errors and fallback

| Event | Default behavior |
| --- | --- |
| Native rejection, including an encrypted PDF | Retry this file with the installed `pdftotext` |
| Launch failure, closed pipe or invalid response | Retry with `pdftotext`, restart native on the next valid input |
| Two consecutive worker failures | Use `pdftotext` for the rest of this reader |
| Valid native response, including rejection | Reset the worker failure count |
| Deadline reached | Raise `TimeoutError`, stop the affected process, allow the next file |
| Interrupt while waiting | Reap the worker and propagate the interrupt |

The native and fallback attempts share a time budget after file validation.
The fallback command comes from PATH and uses
`pdftotext -f 1 -l 3 -nopgbrk -eol unix ABSOLUTE_PATH -`.
There is no password prompt. The wheels do not include this optional
command. If it is missing, an attempted fallback raises `ReaderError`.

For typed errors, call `reader.extract` directly.

- **PDFError** covers a failed fallback or native rejection in strict mode.
- **ReaderError** subclasses `PDFError` and covers an unavailable fallback
  or a worker failure in strict mode. A later request may start a worker.
- **OSError** includes missing files, directories, permission errors and
  timeouts. An embedded NUL or nonregular file raises `ValueError`.

## Command line

```sh
inkskim --help
inkskim --json --timeout 12 a.pdf b.pdf
inkskim --workers 4 --json papers/*.pdf
inkskim --threads 3 first.pdf second.pdf third.pdf
inkskim --no-fallback -- ./-filename.pdf
inkskim --version
```

| Output | Format |
| --- | --- |
| Plain | Preview bytes separated by a form feed. Errors and warnings go to stderr. |
| JSON success | `path`, `text`, `bytes`, `drawings_only`, `backend`, `has_warnings` |
| JSON failure | `path`, `error` |

`--workers N` and `--threads N` select the same setting. Both default to
one. JSON mode writes one line per input. The CLI continues after file failures.
Exit codes are **0** for success (including warnings), **1** for file
failures and **2** for invalid arguments.

## PDF1 wire protocol

Use `inkskim-batch` or the executable returned by `inkskim.native_path()`.
The raw worker processes one request at a time without retries. The parallel
setting belongs to the Python client and the `inkskim` CLI.

1. Write an absolute path followed by NUL. Use UTF-8 on Windows and
   filesystem bytes on Linux and macOS. Flush after each request.
2. Read a header through LF and consume its complete payload.
3. Send the next request or close stdin to exit.

| Header | Payload | Meaning |
| --- | --- | --- |
| `PDF1 123` | Exactly 123 bytes | Decimal length 0–36,000, no trailing delimiter |
| `PDF1 paths` | None | Drawing-only preview |
| `PDF1 error` | None | Document rejected |

Python requests `--diagnostics`. Raw callers can opt in with
`inkskim-batch --diagnostics`. Flagged successes then use
`PDF1 warn 123` or `PDF1 warn paths` with the same payload rules.

Headers and bodies may arrive in fragments. Read by byte count even
when text contains newlines. The client rejects oversized packets,
malformed lengths and premature EOF. Send only regular files.

## Operational limits

- The native process inherits caller permissions. Use isolation appropriate
  to your workload for untrusted PDFs. It provides no sandbox.
- The output cap does not bound decoder memory or total work.
  The fallback captures command output before slicing it.
- File lookup, process startup, OS stalls and cleanup can extend elapsed time.
- The client makes no network requests. A path may still be on a network mount.
- Updating system Poppler leaves the bundled copy unchanged. Rebuild to
  update it or select the [system engine](build.md#supported-configuration).
