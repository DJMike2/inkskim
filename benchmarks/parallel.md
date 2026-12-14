# Parallel PDF previews

**97 PDFs in 227.0 ms with 8 workers · 3.70× the default throughput**

December 13, 2026 · Ubuntu 24.04 x86-64 · Intel Core i7-14700HX · Python 3.12.3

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
- **2** cut elapsed time by 41.2% on this folder.
- **4** is a good starting point for folders on a multicore machine.
- **8** saved another 81.7 ms over four on this batch. The sampled peak
  grew by 12.9 MiB, and total CPU time rose by 139.6 ms.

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
