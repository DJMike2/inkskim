# Parallel PDF previews before release

For the published wheel, see [current measurements](https://djmike2.github.io/inkskim/performance/).

**97 PDFs in 230.2 ms with 8 workers · 3.95× the default throughput**

December 13, 2026 · Ubuntu 24.04 x86-64 · Intel Core i7-14700HX · Python 3.12.3

## Portable wheel

The [hosted build](https://github.com/DJMike2/inkskim/actions/runs/49200312941)
produced six wheels. These timings used the x86-64 manylinux wheel on
Ubuntu. All 64 timed batches reproduced the same 97 reference previews,
one warning and eight drawing-only results with fallback disabled.

| Workers | Median | Range | Time saved | PDFs/s | CPU time | Peak PSS |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **1** | 910.19 ms | 593.59–1016.12 ms | — | 107 | 902.16 ms | 32.5 MiB |
| **2** | 516.00 ms | 331.97–562.11 ms | 43.3% | 188 | 1009.85 ms | 40.8 MiB |
| **4** | 324.14 ms | 278.19–353.20 ms | 64.4% | 299 | 1116.15 ms | 49.1 MiB |
| **8** | 230.21 ms | 158.08–237.66 ms | 74.7% | 421 | 1242.68 ms | 62.4 MiB |

A separate same-session test rotated the previous package and the
manylinux wheel at one and eight workers. Each combination ran 16 times
after warm-up. All previews, flags and positions matched.

| Workers | Previous Linux build | Portable wheel | Change in median time |
| ---: | ---: | ---: | ---: |
| 1 | 876.52 ms | 778.07 ms | −11.2% |
| 8 | 221.98 ms | 229.57 ms | +3.4% |

The ranges overlap. Compiler, allocator and decoder configuration all
changed. The comparison cannot isolate their individual costs. The other
five wheels ran generated fixtures on their respective operating systems.
Only Linux x64 ran this private corpus.

[Wheel measurements and fingerprints](data/portable-20261213.json)

### Standalone verification on December 14

Hiding system character data reduced agreement to 96/97 on the timed
wheel. One document needed the Adobe-Korea1 CID table. With all four
standard tables built in, the [updated worker](data/standalone-20261214.json)
matched 97/97 at 1, 2, 4 and 8 workers both with and without system data.
Every batch retained the same eight drawing-only results and one warning.
This was a correctness check with link-time optimization disabled. The
timings above remain attached to the earlier wheel.

## Previous Linux package

The Python client processed the same 97 completed files with 1, 2, 4
and 8 workers. All **64 timed batches** matched the reference bytes and
the serial reader's input order, eight drawing-only results and one warning.

| Workers | Median | Range | Time saved | PDFs/s | CPU time | Peak PSS |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **1** | 840.60 ms | 681.03–963.78 ms | — | 115 | 840.93 ms | 30.8 MiB |
| **2** | 494.05 ms | 364.06–550.89 ms | 41.2% | 196 | 971.14 ms | 42.7 MiB |
| **4** | 308.73 ms | 270.12–330.36 ms | 63.3% | 314 | 1076.64 ms | 51.7 MiB |
| **8** | 227.00 ms | 172.69–236.10 ms | 73.0% | 427 | 1216.20 ms | 64.6 MiB |

[Timings, memory samples and source fingerprints](data/review-scaling-20261213.json)

## Choosing a count

- **1** stays sequential and uses the least memory. Adding workers cannot
  split a single document.
- **2** cut elapsed time by 43.3% on this folder with the portable wheel.
- **4** is a good starting point for folders on a multicore machine.
- **8** saved another 93.9 ms over four with the portable wheel. The sampled
  peak grew by 13.3 MiB, and total CPU time rose by 126.5 ms.

These are examples. The [batch API](../docs/api.md#parallel-batches)
accepts any positive integer. Choose a count that fits your available
memory and CPU. An expensive document can determine the time for a
small batch even when other workers finish early.

## How the test ran

- The input was a private collection of 119,839,954 bytes. Each request
  previews up to three pages and 36,000 UTF-8 bytes. No OCR or fallback.
- The baseline used the same Python API and native executable as the
  parallel runs. It checked each preview against
  `pdftotext -f 1 -l 3 -nopgbrk FILE -` through the cap.
- Each setting got one warm-up batch. Two cycles of rotations and their
  reverses gave 16 timed batches per setting. The OS file cache stayed
  enabled. Linux scheduled workers across the machine's 28 logical CPUs.
- Timing covers `read_batch`, including thread and process creation,
  extraction, result ordering and shutdown. Imports, file discovery,
  reference generation and output comparison ran outside the timer.
- CPU time sums Python and child process work. Each row reports the
  median of that metric and the median wall time independently.

Memory came from five separate batches per count. A separate observer
sampled Linux `smaps_rollup` across the Python client and active native
workers, sleeping 1 ms between samples. Proportional set size (PSS)
apportions shared pages. The table gives the median of sampled peaks.
Brief peaks can be missed.

CPU speed, disk cache and document complexity affect these results.
Compare counts within this series. The [library comparison](competition.md)
used a different session and restricted every reader to one logical CPU.

## Checking the difference between sessions

The [original parallel run](data/parallel-20261213.json) measured 235.23,
127.44, 80.42 and 57.69 ms at 1, 2, 4 and 8 workers. Eight workers reached
4.08× the default throughput in that session.

To isolate the code change, a separate test rotated both packages and
both worker settings in a single session. Each combination ran 16 times
after warm-up. All 97 previews matched on every run.

| Workers | Previous package | Reviewed package |
| ---: | ---: | ---: |
| 1 | 235.72 ms | 238.29 ms |
| 8 | 56.94 ms | 55.35 ms |

The ranges overlap at both counts. These measurements show no clear
regression. The [raw results](data/review-scaling-20261213.json) include
the run order and times under `paired`.

## Measure another folder

Install the package, make sure `pdftotext` is available, then run

```sh
python benchmarks/scaling.py ./papers --workers 1 2 4 8 --cycles 2
python benchmarks/scaling.py ./papers --workers 1 3 6 --cycles 1
```

The [harness](scaling.py) reports timing and agreement. Its optional
`--manifest` accepts a local list of NUL-terminated absolute PDF paths
in the selected folder. It omits private paths and preview contents.
