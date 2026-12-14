# Bundled worker validation

December 12–13, 2026 · Ubuntu 24.04 x86-64 · Intel Core i7-14700HX · GCC 13.3

The profiles below predate the portable wheels. For installation builds see
the [wheel measurements](parallel.md#portable-wheel).

## Linux source check before portability

**97/97 byte matches · 8 drawing-only results · 1 diagnostic · 0 fallbacks**

Each native worker ran eight times on logical CPU 8. The two builds
alternated starting positions and both reported diagnostics. These
timings cover startup through shutdown, with one process handling the
whole batch. See [parallel batches](parallel.md) for the Python API.

| Native batch | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Previous package audit | 484.0 ms | 517.9 ms | 741.0 ms |
| Reviewed worker | 506.7 ms | **508.1 ms** | 901.7 ms |

The medians differ by 9.8 ms. The ranges overlap, so this run alone
cannot establish a speed change.

| Profile | Original 0.1.0 | Reviewed worker | Reduction |
| --- | ---: | ---: | ---: |
| User-space instructions | 5,734,319,393 | 2,291,063,984 | 60.05% |
| Recorded calls | 122,682,913 | 31,102,495 | 74.65% |
| Positioned reads | 40,386 | 2 | >99.99% |

The worker made 1,374 system calls, including 172 mappings and 485
memory-advice calls. Mapped pages can still require disk reads. Callgrind
reported its program-break warning again. Its counts include library
code and may differ from hardware counters. Profilers ran separately.

[Paired samples and build fingerprints](data/review-20261213.json) ·
[Callgrind](data/review-callgrind-20261213.out.gz) ·
[strace](data/review-strace-20261213.txt) ·
[Original profiles](README.md#fresh-wheel-profile)

All **54 tests** passed on each of the four release configurations.
The four workers and a sanitizer build matched all 26 packed cases and
agreed on the 1,800 damaged files. Each recovered 750 previews, including
150 with warnings, and rejected the other 1,050. The lexer and decoder
checks also repeated the [earlier results](#validation-of-the-rebuilt-package).

## Earlier package audit

This worker powered the [four-reader repeat](competition.md#repeat-with-the-rebuilt-package)
and the initial parallel benchmark. It matched the same 97 previews
and flags under the same eight-run protocol.

| Native batch | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Before the source and packaging review | 392.3 ms | 406.2 ms | 546.5 ms |
| Rebuilt worker | 368.5 ms | **387.8 ms** | 464.9 ms |

The timings overlap. These edits targeted maintenance and attribution.
The 18.4 ms median difference is too small relative to the spread to
attribute a speed improvement to the cleanup.

| Separate profiles | Original 0.1.0 | Rebuilt worker | Reduction |
| --- | ---: | ---: | ---: |
| User-space instructions | 5,734,319,393 | 2,325,793,675 | 59.44% |
| Recorded calls | 122,682,913 | 34,404,390 | 71.96% |
| Positioned reads | 40,386 | 2 | >99.99% |

The system call counts and Callgrind warning were the same as in the
[Linux run](#linux-source-check-before-portability).

[Paired samples and build fingerprints](data/audit-20261213.json) ·
[Callgrind](data/audit-callgrind-20261213.out.gz) ·
[strace](data/audit-strace-20261213.txt) ·
[Original profiles](README.md#fresh-wheel-profile)

### Validation of the rebuilt package

| Check | Result per configuration |
| --- | --- |
| Unit suite | 44 tests passed on each of the four release configurations |
| Packed catalogs and nested fonts | 26/26 matched |
| Completed PDFs | 97/97 matched, including with mapping disabled on the bundled and sanitizer builds |
| 1,800 generated damaged files | 750 recovered previews, including 150 with warnings, and 1,050 expected rejections |
| Lexer | 6,362 token records matched the installed reference |
| Decoder | 5,760 records matched the saved reference digest in each of six configurations |

The four configurations used the bundled engine with and without its
allocator, and system Poppler with libdeflate or zlib. A fifth build
ran the native tests under AddressSanitizer and UndefinedBehaviorSanitizer
with [documented exclusions](../docs/build.md#sanitizer-build).

The [recovery test](recovery_cases.py) generated 12 variants for each
of 150 seeds. All five builds agreed with the reference on each byte
and rejection. Diagnostic counts describe successful recoveries only.
These are synthetic inputs. They do not estimate the prevalence of
damaged PDFs.

## Reliability and recovery

The [December 13 comparison](data/reliability-20261213.json) used the same 97
completed PDFs and logical CPU 8. Every timed preview matched the previous build
byte for byte. The native comparison also checked against `pdftotext`.

All eight drawing-only classifications were preserved in the normal native runs.
One input consistently raised the new diagnostic flag, with no difference in
text.

| Median time for 97 files | Before | With recovery | Rounds per build |
| --- | ---: | ---: | ---: |
| Native worker, diagnostics enabled on the new build | 416.5 ms | 420.7 ms | 16 |
| Normal Python batch | 224.4 ms | 223.9 ms | 8 |
| Python batch after a simulated worker exit | 2,661.6 ms | 232.9 ms | 4 |

Compare **within each row**. The native runs used four cycles of forward and
reverse rotations. CPU frequency varied substantially, with individual times
ranging from 214 to 920 ms. The median rose by 4.2 ms (1.0%).

The Python runs were timed separately and alternated which build ran first. The
0.5 ms difference in normal Python operation was within the observed variation.

The Python timer includes reader creation, collection of all previews and
shutdown. The old client called `extract` in a loop. The new client consumed
`extract_many`.

For the recovery test each client first read a fixture, then the harness
terminated that client's worker and waited for it to exit. Timing began
immediately before sending the 97 inputs. The previous reader used 97 fallback
processes.

The new reader used one and returned to native extraction for the next 96
inputs. This reduced the median by 91.3%. This test measures recovery cost. It
provides no estimate of crash frequency.

| Separate native profiles | Before | With diagnostics |
| --- | ---: | ---: |
| User-space instructions | 2,325,759,096 | 2,325,846,949 |
| Recorded calls | 34,404,343 | 34,404,390 |
| System calls | 1,374 | 1,374 |

The baseline counts come from the cleanup run. The new
[Callgrind trace](data/reliability-callgrind-20261213.out.gz) had the same
program-break warning explained below. The [system call summary](data/reliability-strace-20261213.txt)
came from a separate run. Neither profiler ran during timing.

At that stage, all 42 unit tests passed on the four configurations below. Those
builds and an instrumented build matched the 97-file corpus with diagnostics
enabled. The default and sanitizer builds also matched with mapping disabled.

Tests covered a recoverable missing page, a damaged stream returning zero bytes,
timeouts, a terminated worker, and an injected `SIGBUS` exit status for the
replacement worker settings.

On 1,800 generated damaged inputs, each of the five workers matched
750 previews and 1,050 rejections in both protocol modes. Diagnostics
flagged 150 of those previews. The flag records what the parser reported.
It cannot identify every damaged file.

## Changes after the engine repairs

The [December 12 comparison](data/cleanup-20261212.json) measured the cleaned
worker against the repaired build in a separate session. Both returned identical
preview bytes and statuses on all 97 files in all eight rounds.

The worker uses the same page checks in both engines and skips a repeated search
for ink markers.

| Measurement for 97 PDFs | Before cleanup | After cleanup |
| --- | ---: | ---: |
| Median native batch | 0.4698 s | 0.4776 s |
| User-space instructions | 2,327,055,943 | 2,325,759,096 |
| Recorded calls | 34,432,167 | 34,404,343 |
| System calls | 1,374 | 1,374 |

The observed median increased by 7.8 ms (1.7%). The ranges overlapped. The
timing comparison used two cycles of forward and reverse rotations on logical
CPU 8. Compare times within this table because CPU frequency varied across
sessions.

The earlier profile supplies the baseline counts. The new [Callgrind
trace](data/cleanup-callgrind-20261212.out.gz) and [strace
summary](data/cleanup-strace-20261212.txt) came from separate runs. The same
Callgrind warning described below occurred during profiling.

All 30 unit tests passed in four configurations. The builds used the bundled
engine with its allocator enabled and disabled, and the system engine with
libdeflate and zlib.

The four builds and the sanitizer build each matched 750 previews and 1,050
rejections on the synthetic recovery suite. The original 97 files also matched
with memory mapping disabled.

## Original engine comparison

The repaired worker returned the reference preview bytes and the same worker
statuses for **97 of 97 files** in each of eight native batches. The median
batch took **0.3950 s**, 56.3% less time than 0.1.0 and 38.9% less than the
indexed prototype.

The direct comparison includes that prototype independently of which earlier
version was used during development.

| Worker | Minimum (s) | Median (s) | Maximum (s) |
| --- | ---: | ---: | ---: |
| 0.1.0 | 0.8275 | 0.9037 | 1.7389 |
| Indexed prototype (3.843 billion instructions) | 0.6118 | 0.6461 | 0.9393 |
| Bundled worker before repairs | 0.3656 | 0.3848 | 0.4440 |
| Bundled worker after repairs | 0.3788 | 0.3950 | 0.4885 |

The input was the original set of 97 PDFs totaling 119,839,954 bytes.
An explicit private manifest froze the selection. Each timed batch uses a new
process pinned to logical CPU 8.

The timer includes startup, sending the path list, receiving all replies and
waiting for exit. Each of four starting orders also runs in reverse. CPU
frequency and other system load can vary. The measurements describe this
workload.

The repairs added 10.2 ms to the observed median (2.7%). The timing ranges
overlap, so this run cannot establish the exact cost.

For every response, `compare_workers.py` compares the preview with the first
36,000 bytes from `pdftotext -f 1 -l 3 -nopgbrk FILE -` and checks the worker
status against the other runs. Eight inputs returned `PDF1 paths`. No fallback
was used.

File discovery, reference generation, Python client dispatch and the organizer
are outside the timer.

## Instructions and system calls

One separate Callgrind 3.22.0 run of the repaired executable recorded
**2,327,055,943 user-space instructions** and **34,432,167 calls**. The 0.1.0
trace recorded 5,734,319,393 instructions and 122,682,913 calls. The indexed
prototype used about 3.843 billion instructions.

The earlier bundled build used 2,328,169,533 instructions during review. These
are instrumented counts, including library work. Callgrind reported a
program-break growth warning during the bundled runs.

The workers finished, but the allocator can behave differently under
instrumentation. No instrumentation ran inside the timing loop.

A separate strace run counted **1,374 system calls**, including 172 mappings,
485 memory-advice calls and 2 positioned reads. The earlier bundled worker made
1,223 system calls in the review.

A trial that reclaimed every unused size class without sorting the free slabs
took 2,486 calls, including 1,597 memory-advice calls. The repaired allocator
groups unused address ranges and retains the lowest warm slabs.

In a separate sequential run, the worker stayed open for 100 ms after its last
reply. Linux `smaps_rollup` recorded 9,152 KiB of private memory before repairs
and 7,124 KiB after them, summing Private_Clean and Private_Dirty.

This one idle sample depends on which libraries are shared at the time.

## Memory regression

A synthetic catalog contains an object stream with trailing legal whitespace.
Each row uses the median peak resident set size of three fresh workers per
configuration, measured by GNU time. All replies retained the expected nested
font mappings.

Peak RSS includes mapped pages and shared libraries. It differs from private or
idle memory.

| Extra whitespace | PDF bytes | Before (MiB) | After (MiB) |
| --- | ---: | ---: | ---: |
| 0 MiB | 1,500 | 8.32 | 8.25 |
| 4 MiB | 5,631 | 17.23 | 13.25 |
| 16 MiB | 17,851 | 29.21 | 13.36 |
| 64 MiB | 66,773 | 140.71 | 13.30 |

The old copy loop grew with the expanded object stream. The repaired
engine uses sequential parsing when it cannot provide a complete view.
Other PDF structures and live objects can still consume additional memory.
See [the engine limits](../docs/engine.md).

## Checks at the time of the repairs

- Twenty-six unit tests cover the Python client, native protocol,
  allocator, drawing filters, input selection and failure handling.
- Twenty-six generated packed catalogs exercise nested fonts and large
  streams, with and without mapped reads. The file test truncates a
  temporary input after opening it in offset-read mode.
- The recovery suite generates 12 structural changes for each of 150
  synthetic PDFs. There were 750 matching previews and 1,050 matching
  rejections. Rejections are counted separately from byte matches.
  These cases replace the previous local discovery procedure. Earlier
  claims of full byte parity on additional private inputs were withdrawn
  because some native rejections had been counted as matches.
- The original 97 also matched in a separate run with mapped reads
  disabled and in builds with the system allocator or installed Poppler
  using either libdeflate or zlib.
- The lexer matched 6,362 token records from the installed Poppler build.
  The decoder matched 5,760 records per setting across six configurations
  against the unmodified Ubuntu Poppler source build.
- The sanitizer build instruments C and C++ with the exceptions recorded
  in [the build guide](../docs/build.md). The allocator is tested directly
  and by comparison with a separate allocator-off worker.

## Evidence and reproduction

The [original native results](data/bundled-20261212.json) contain timing
samples, run order, peak RSS, build options and the executable fingerprint.

The [original source manifest](data/bundled-sources-20261212.txt) covers all
files under `native/`, the root CMake configuration and `pyproject.toml`. The
[Callgrind trace](data/bundled-callgrind-20261212.out.gz) uses a
package-relative executable path.

The [strace summary](data/bundled-strace-20261212.txt) groups timing and counts
by system call. No PDF paths, input hashes, text or private documents are
distributed.

Use a folder of completed PDFs. The optional manifest consists of NUL-terminated
absolute paths to distinct regular PDF files directly inside that folder.
Directory scans omit symbolic links and subfolders. Keep the manifest local.

Omit the manifest to select the folder's direct PDF files. Set `WORKER`
to the current executable, `AUDITED` to the previous package audit build
and `RELIABLE` to the earlier recovery build.
Earlier comparisons also require the corresponding older executables
and matching libraries. The indexed build used its own private libraries.

```sh
taskset -c 8 python benchmarks/compare_workers.py "$FOLDER" --manifest "$MANIFEST" --cycles 2 \
  --worker "before=$AUDITED" --worker "reviewed=$WORKER" --diagnostics before --diagnostics reviewed
taskset -c 8 python benchmarks/compare_workers.py "$FOLDER" --manifest "$MANIFEST" --cycles 2 \
  --worker "before=$RELIABLE" --worker "audited=$AUDITED" --diagnostics before --diagnostics audited
taskset -c 8 python benchmarks/compare_workers.py "$FOLDER" --manifest "$MANIFEST" --cycles 4 \
  --worker "before=$CLEANED" --worker "reliable=$RELIABLE" --diagnostics reliable
taskset -c 8 python benchmarks/compare_workers.py "$FOLDER" --manifest "$MANIFEST" --cycles 2 \
  --worker "before=$REPAIRED" --worker "cleaned=$CLEANED"
taskset -c 8 python benchmarks/compare_workers.py "$FOLDER" --manifest "$MANIFEST" \
  --worker "release=$RELEASE" --worker "indexed=$INDEXED" \
  --library-dir "indexed=$INDEXED_LIBS" --worker "before=$BEFORE" --worker "fixed=$REPAIRED"
python benchmarks/packed_memory.py "$WORKER" --before "$BEFORE"
python benchmarks/recovery_cases.py "$BEFORE" "$WORKER"
python benchmarks/recovery_cases.py --diagnostics "$WORKER"
python benchmarks/verify.py --check-current
```

The ordinary verifier checks recorded measurements and historical snapshots. It
links successive comparisons by executable SHA-256 and compares native sources
and the Python reader with the latest run. The additional `--check-current`
option requires a matching tree.

Keep the existing manifests unchanged when recording a later build.
