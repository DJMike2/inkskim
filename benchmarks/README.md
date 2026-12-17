# Measurements

**97 PDFs · 119,839,954 bytes · 3 files with extensive handwriting**

Ubuntu 24.04 x86-64 · Intel Core i7-14700HX · December 12–15, 2026

These tests preview the first three pages through 36,000 UTF-8 bytes.
The folder was private. The archive excludes the PDFs, names and text.
CPU speed varied, so compare measurements within one series.

## Published 0.1.0 wheel

The [Linux x64 wheel on PyPI](https://pypi.org/project/inkskim/0.1.0/)
matched all 97 reference previews in 64 timed batches. The eight-worker
median was **232 ms**, or **418 previews/s**. One worker took **951 ms**.
See [worker counts and test conditions](https://djmike2.github.io/inkskim/performance/).

A separate single-CPU test alternated four rounds of the Python reader
and one `pdftotext` process per file. The medians were **477 ms** and
**6.41 s** respectively. Both include startup, extraction, hashing and
shutdown. Reusing a process contributes to the difference.

| Single native process | [Early prototype](#fresh-wheel-profile) | PyPI wheel |
| --- | ---: | ---: |
| User-space instructions | 5,734,319,393 | 2,407,320,732 |
| Recorded calls | 122,682,913 | 30,885,158 |
| Positioned reads (`pread64`) | 40,386 | 2 |

The [Callgrind trace](data/pypi-callgrind-20261215.out.gz) includes shared
libraries and excludes Python. Callgrind reported a program-break warning.
An independent replay under instrumentation matched the same 97 previews.
The [strace summary](data/pypi-strace-20261215.txt) records 824 system calls,
including 134 memory mappings. Mapped pages can still require disk reads.

[December 15 samples, run order and wheel fingerprints](data/pypi-20261215.json) ·
[Reproduce the measurements](#repeat-on-your-own-inputs)

## Earlier experiments

| Report | What the timer includes |
| --- | --- |
| [Eight PDF readers](competition.md) | Python extraction, text agreement, CPU time and a repeat with the rebuilt package. |
| [Parallel batch performance](parallel.md) | The same Python client with 1, 2, 4 or 8 independent workers. |
| [Bundled worker history](bundled.md) | Native startup, path transfer, 97 previews and shutdown. Separate Python measurements cover normal operation and recovery after a worker exit. |
| [System-library experiments](internals.md) | Native batches with older workers, replacement libraries and a separate lexer experiment. |
| [0.1.0 through Python](#inkskim-010-through-python) | Python dispatch, worker processes, hashing and cleanup. |
| [Application history](history.md) | Preparation of all 275 files, including non-PDF inputs and application caching. |

The [archive guide](archive/README.md)
identifies the source snapshots and the target for each experimental patch.

## InkSkim 0.1.0 through Python

The December 12 build used the same version number during development.
The [published wheel](#published-010-wheel) came later.

On December 12, 2026, the installed Python package with native fallback disabled
matched the installed Poppler 24.02.0 command through the byte cap on all
97 PDFs, in each round. Runtime was Python 3.12.3. Both sides ran under the
same CPU affinity. The OS file cache was left alone.

| Round | First to run | Per-file pdftotext | One InkSkim reader |
| --- | --- | ---: | ---: |
| 1 | pdftotext | 5.3371 s | 0.8712 s |
| 2 | InkSkim | 5.8972 s | 1.1670 s |
| 3 | pdftotext | 5.1838 s | 1.3439 s |
| 4 | InkSkim | 5.9213 s | 1.0655 s |
| **Median** | | **5.6172 s** | **1.1162 s** |

**80.13% less elapsed time, or 5.03× throughput.** The comparison includes
the cost of starting 97 copies of the reference program versus one InkSkim
process. The speedup also reflects that startup difference.

Both measurements include
Python dispatch, process startup, extraction, hashing and cleanup. Input
discovery and imports are outside the timer.

The reference command is
`pdftotext -f 1 -l 3 -nopgbrk FILE -`. The harness hashes the first 36,000
output bytes and refuses to report success on a mismatch. The client supplies
a 12-second limit per file. See [full-precision JSON](data/python-20261212.json).

### Fresh wheel profile

The installed native program processed the same 97 files in a single process
under Callgrind 3.22.0. It recorded **5,734,319,393 user-space instructions**
and **122,682,913 calls**. A separate strace run counted **40,386 positioned
reads**.

This trace covers the worker and dynamic libraries, excluding Python, the kernel
and hardware cycle counts. The [earlier profiles](history.md#series-3-profiles) started two processes,
each with its own initialization, on a separately built executable. The counts
use different runs and boundaries.

The [compressed Callgrind trace](data/wheel-callgrind-20261212.out.gz) preserves
the recorded events. The absolute path of the local installed executable was
replaced by its package-relative path.

The [strace summary](data/wheel-reads-20261212.txt) covers calls to `pread64`
only. Its traced time is not a wall-time benchmark. Inspect the trace with the
following commands.

```sh
mkdir -p build
gzip -dc benchmarks/data/wheel-callgrind-20261212.out.gz > build/wheel.callgrind
callgrind_annotate --auto=no build/wheel.callgrind
callgrind_annotate --auto=no --inclusive=yes build/wheel.callgrind
```

## Original application measurements

[Three iterations on 275 files](history.md) cover preparation and cache
hits in the host application. The third pass reduced median preparation
time from **2.2961 s to 1.2264 s**. The PDF-only sum of per-file medians
fell from **1.9751 s to 0.9543 s**.

| Series 3 profile | Previous | Updated | Reduction |
| --- | ---: | ---: | ---: |
| Instructions | 13,414,155,984 | 5,752,546,085 | 57.12% |
| Calls | 311,219,014 | 122,899,614 | 60.51% |
| Lexer reads | 51,746,564 | 17,827,737 | 65.55% |
| Huffman lookups | 13,955,035 | 1,925,610 | 86.20% |
| Heap allocations via malloc | 3,154,441 | 2,339,955 | 25.82% |
| Positioned reads, separate trace | 92,913 | 40,386 | 56.53% |
| Characters submitted to layout | 234,711 | 234,711 | 0% |

Callgrind measures user-space work under instrumentation. Self costs
exclude callees. Inclusive costs overlap. Library dispatch stubs count as
calls. The host blocked access to hardware counters.

### Data inventory

| Files | Contents |
| --- | --- |
| [Preparation](data/preparation-20261212.csv) | All 30 reads and repeats in series order |
| [Function profiles](data/pdf-functions-20261212.csv) | 1,385 rows of self instructions and incoming calls for two builds and two PDF groups |
| [Trials](data/instruction-trials-20261212.csv) · [File reads](data/reads-20261212.csv) · [PDF groups](data/pdf-groups-20261212.csv) | Intermediate builds and per-group medians, rounded independently |
| [0.1.0](data/native-0.1.0-sha256.txt) · [Development](data/native-sha256.txt) | Source fingerprints for the [archived workers](archive/README.md) |
| [Discovery log](../docs/discovery.md) | Rejected experiments and profiling limits |

Matching Ubuntu debug symbols resolved some stripped functions. The
remaining unresolved addresses are grouped by library.

## Repeat on your own inputs

From the repository root after installation, run

```sh
python benchmarks/scaling.py ./papers --workers 1 2 4 8 --cycles 2
python benchmarks/compare.py --rounds 4 ./papers
python benchmarks/compare.py --rounds 4 --trace build/profile ./papers
python benchmarks/verify.py
```

The first command measures worker scaling. The second compares the two
readers on the same files. The third adds separate Callgrind and strace
runs after timing. Install `valgrind` and `strace` for that
option and give it a new output directory.

To reproduce the original affinity when logical CPU 8 is available, prefix the
comparison commands with `taskset -c 8`. You can also pass individual paths. Directory
scanning is nonrecursive. Use PDFs readable by both engines without passwords.
No fallback is allowed.

The script prints aggregate JSON without names, document hashes or text. Locally
generated trace files can include absolute executable paths.

The verifier checks recorded arithmetic, traces and historical source
fingerprints. Add `--check-current` to require the latest measured CMake,
native and Python sources. The release version and URLs are tracked
separately from the engine. The [portable wheel run](data/portable-20261213.json)
records the hosted Linux x64 wheel, its native executable and Python
sources. It also compares that wheel with the previous Linux package.

The [standalone check](data/standalone-20261214.json) covers the later
addition of four built-in character tables. It records the local worker
and compares all four batch sizes with and without system data.

The earlier [package check](data/package-20261213.json)
covers the GitHub links added to `pyproject.toml` after profiling. Its
worker and Python files matched the measured build byte for byte.
Both one and four workers matched the reference on all 97 PDFs.

The [parallel timings](data/review-scaling-20261213.json)
link to the [reviewed worker](data/review-20261213.json) by executable SHA-256.

The original private corpus, older binaries and host application are not part of
this release. Use your own data for independent measurements.
