# Performance

**97 PDF previews in 232 ms** with eight workers, or **418 PDFs per second**.
All 97 previews matched `pdftotext` byte for byte within the preview limit.

## Choose a worker count

Use one worker for individual PDFs. Try four for a folder. Eight gave the
shortest time in this test and used more total CPU time.

| Workers | Time for 97 PDFs | PDFs/s | Speedup | CPU time |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 951 ms | 102 | 1.00× | 941 ms |
| 2 | 536 ms | 181 | 1.78× | 1,047 ms |
| 4 | 329 ms | 295 | 2.89× | 1,142 ms |
| 8 | 232 ms | 418 | 4.10× | 1,244 ms |

Workers process different PDFs. Adding workers cannot speed up a single
file. Each worker also needs memory for its own process and decoder.

## Why use a batch?

Calling `inkskim.read()` in a loop starts a new reader for each file.
A batch keeps readers open. In a separate test restricted to one logical
CPU, one reusable InkSkim reader finished in **477 ms** versus **6.41 s**
for 97 separate `pdftotext` commands. That is **13.45× the throughput**,
including process startup on both sides.

The two experiments ran separately. Compare rows within each experiment.
CPU frequency varied enough to affect the absolute times.

## What changed inside the worker?

We compared an early development build with the Linux x64 wheel published
as 0.1.0. Both processed the same 97 PDFs in one native process.

| Callgrind metric | Early build | Published wheel | Reduction |
| --- | ---: | ---: | ---: |
| User-space instructions | 5.73 billion | 2.41 billion | 58.0% |
| Recorded calls | 122.68 million | 30.89 million | 74.8% |

These counts include native libraries and exclude Python and the kernel.
They measure work under instrumentation. They do not predict the percentage
of time saved. The [engine guide](engine.md) explains what the reader skips.

## How we measured

- **Inputs.** 97 completed PDFs totaling 119,839,954 bytes, including three
  with extensive handwriting. Ten had no text after whitespace cleanup.
  An empty result counts as a match when the reference is also empty.
- **Scope.** Up to three pages and 36,000 UTF-8 bytes per file. No OCR or
  fallback. The reference used `pdftotext -f 1 -l 3 -nopgbrk FILE -`.
- **Machine.** Intel Core i7-14700HX, Ubuntu 24.04 x86-64, Python 3.12.3,
  Poppler 24.02.0 and the [InkSkim 0.1.0 wheel](https://pypi.org/project/inkskim/0.1.0/).
- **Parallel timing.** Median of 16 batches per setting after warm-up.
  Each call included worker startup, extraction, ordered results and
  shutdown. File discovery, imports and reference checks ran outside the timer.
  The eight-worker runs ranged from 161 to 512 ms.
- **Serial comparison.** Median of four alternating rounds per reader on
  logical CPU 8, including hashing. The operating system file cache stayed enabled.

See the [samples, profiles and reproduction commands](https://github.com/DJMike2/inkskim/tree/main/benchmarks)
or the [earlier eight-reader study](https://github.com/DJMike2/inkskim/blob/main/benchmarks/competition.md).

## Time your own folder

```python
from pathlib import Path
from statistics import median
from time import perf_counter
import inkskim

paths = sorted(Path("papers").glob("*.pdf"))
if not paths:
    raise SystemExit("Put a few PDFs in the papers folder first")

for workers in (1, 2, 4, 8):
    samples = []
    for _ in range(5):
        start = perf_counter()
        results = inkskim.read_batch(paths, workers=workers, fallback=False)
        samples.append(perf_counter() - start)
        if any(item.error for item in results):
            raise SystemExit("Check unreadable files before comparing times")
    print(f"{workers} workers, {len(paths)} files, {median(samples):.3f} s")
```
