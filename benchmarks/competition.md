# Eight readers on 97 PDFs

**Three-page text previews · 36,000 UTF-8 bytes · one logical CPU**

InkSkim was fastest in each recorded round on this folder. All readers
returned text on 87 files and reported zero extraction errors. Among the
seven alternatives to `pdftotext`, only InkSkim matched all 97 previews
byte for byte.

[All readers](#all-eight-readers) · [Repeat](#repeat-with-the-rebuilt-package) ·
[Text agreement](#what-the-readers-returned) · [Run it](#try-your-own-folder)

## All eight readers

Three rounds on December 13, 2026. Each row covers all 97 PDFs. The
comparison used the [reliability build](data/reliability-20261213.json)
before the source and packaging review.

| Reader | Median (s) | Range (s) | CPU (s) | ms/PDF | PDFs/s | Time vs InkSkim |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **InkSkim** | 0.933 | 0.221–0.956 | 0.930 | 9.62 | 104.00 | 1.00× |
| PyMuPDF | 2.888 | 1.361–5.669 | 2.887 | 29.77 | 33.59 | 3.10× |
| pypdfium2 | 2.988 | 0.710–2.995 | 2.987 | 30.80 | 32.46 | 3.20× |
| pypdf | 6.781 | 6.713–28.004 | 6.780 | 69.91 | 14.30 | 7.27× |
| pdftotext | 10.759 | 2.684–12.377 | 10.566 | 110.92 | 9.02 | 11.53× |
| pdf_oxide | 12.521 | 2.989–12.522 | 12.518 | 129.09 | 7.75 | 13.42× |
| pdfminer.six | 36.800 | 24.895–106.837 | 36.794 | 379.38 | 2.64 | 39.45× |
| pdfplumber | 149.093 | 127.057–151.315 | 149.046 | 1537.04 | 0.65 | 159.85× |

Wall and CPU times are separate medians. The last three columns use
the median wall time. Milliseconds per PDF is an average across the
batch, including startup. It does not predict single-file latency.

**Read the ranges.** Several readers varied by over 4× as machine speed
changed. For example, pypdfium2 ran in 0.710 s in round one and 2.995 s
in round three. A small difference in rank here is weak evidence.

[Three-round samples, order, versions and fingerprints](data/competitors-20261213.json)

## Repeat with the rebuilt package

We repeated the two fastest alternatives and the reference using the
[rebuilt worker](data/audit-20261213.json) and its matching Python client.
Each reader ran four times on the same inputs, with the order varied.

| Reader | Median (s) | Range (s) | CPU (s) | ms/PDF | PDFs/s | Time vs InkSkim |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **InkSkim** | 0.421 | 0.382–0.500 | 0.420 | 4.34 | 230.55 | 1.00× |
| pypdfium2 | 1.228 | 1.159–1.471 | 1.228 | 12.66 | 79.00 | 2.92× |
| PyMuPDF | 2.483 | 2.322–2.786 | 2.483 | 25.60 | 39.06 | 5.90× |
| pdftotext | 4.755 | 4.470–5.258 | 4.643 | 49.03 | 20.40 | 11.30× |

The rebuilt package delivered **2.92× the throughput of pypdfium2** in
this repeat. PyMuPDF and pypdfium2 swapped rank between sessions.
The two sets of timings have different run conditions. The change from
0.933 s to 0.421 s cannot be credited to source cleanup.

[Four-round samples and fingerprints](data/repeat-20261213.json) ·
[Before and after in the same session](bundled.md#earlier-package-audit)

## What the readers returned

Each cell counts whole PDFs out of 97, except the character totals.
The figures were stable in every measured round, including the repeat.
Ten inputs had no text after normalization. Those inputs count toward
agreement when both previews match.

| Reader | Version | Exact bytes | Normalized | Normalized characters |
| --- | --- | ---: | ---: | ---: |
| **InkSkim** | 0.1.0 development | **97** | **97** | 219,465 |
| pdftotext | 24.02.0 | 97 | 97 | 219,465 |
| [PyMuPDF](https://pypi.org/project/pymupdf/) | 2.2 | 10 | 20 | 219,657 |
| [pypdfium2](https://pypi.org/project/pypdfium2/) | 5.15.2 | 10 | 20 | 219,525 |
| [pypdf](https://pypi.org/project/pypdf/) | 7.3.1 | 10 | 20 | 218,973 |
| [pdf_oxide](https://pypi.org/project/pdf-oxide/) | 0.3.78 | 10 | 19 | 222,140 |
| [pdfminer.six](https://pypi.org/project/pdfminer.six/) | 20260107 | 0 | 23 | 222,499 |
| [pdfplumber](https://pypi.org/project/pdfplumber/) | 0.11.11 | 10 | 19 | 222,499 |

- **Exact** compares capped bytes with `pdftotext -f 1 -l 3 -nopgbrk FILE -`.
- **Normalized** decodes UTF-8 with replacement, applies Unicode NFKC
  and drops whitespace. Reading order and punctuation still matter.
- **Characters** is the total length of those normalized strings.
  Nonempty results contain at least one character after normalization.
  Failed reads count separately from empty output.

The reference and InkSkim both use Poppler. This tests compatibility
with a specific command. Different line or column order, ligatures,
page separators or whitespace can change a result. There is no manually
transcribed ground truth here. Extra characters can include duplicates.

A preliminary run stopped when pdfminer.six output varied between
processes. Its timings are excluded. Both complete series fixed
`PYTHONHASHSEED=0` and recorded differences from the first round.
No reader varied in those series. The pilot's cause remains unconfirmed.

## Test conditions

| Setting | Value |
| --- | --- |
| Machine | Intel Core i7-14700HX, Ubuntu 24.04 x86-64, CPython 3.12.3 |
| Inputs | 97 completed local PDFs, 119,839,954 bytes, including 3 heavily annotated files |
| Scheduling | Logical CPU 8, sequential batches, imports in a fresh interpreter per reader and round |
| Cache | Same file order, OS cache left enabled, no application cache |
| Wall time | Open files, extract text, cap output, collect results and close resources |
| CPU time | Python process plus user and system time of waited-for subprocesses |
| Outside timer | Discovery, imports, version checks, hashing and normalization |
| Isolation | Local, network disabled, read-only access to the input folder |

### What each adapter did

| Reader | Text path |
| --- | --- |
| InkSkim | One `Reader(fallback=False)` with native startup and shutdown inside the timer |
| pdftotext | One subprocess per input, including 97 startups and exits |
| PyMuPDF | `page.get_text("text")` |
| pypdfium2 | `page.get_textpage().get_text_bounded()` |
| pdf_oxide | `document.extract_text(index)` |
| pypdf | `PdfReader` with up to three calls to `page.extract_text()` |
| pdfminer.six | `extract_text(path, maxpages=3)` |
| pdfplumber | `open(path, pages=[1, 2, 3])` and `page.extract_text()` |

The [adapters](competitors.py) use ordinary text APIs. They concatenate
page strings without extra separators and keep the first 36,000 encoded
bytes. Library-provided separators remain. InkSkim can stop processing
later pages once the cap is reached. Other readers may finish more layout
or page-tree work before the adapter applies the cap.

### Where this comparison ends

- These are previews on a private collection. Full documents, cold
  startup, scans requiring OCR, forms, tables and rendering need
  separate tests. General-purpose libraries offer features outside this task.
- A fresh command per file makes the reference useful for measuring
  replacement cost. It does not isolate Poppler parsing speed.
- One core and fixed thread settings limit parallelism. Frequency was
  unlocked. Neither the machine nor the corpus represents every workload.
- The comparison did not measure peak memory across readers. See the
  [separate worker memory tests](bundled.md#memory-regression) for InkSkim.
- The private manifest, individual hashes and document contents stay local.
  Both InkSkim snapshots used the same development version. The JSON
  records distinguish their executable and Python reader hashes.

## Try your own folder

Use an isolated environment on a compatible Linux host with the
[build dependencies](../docs/build.md#supported-configuration) and
`pdftotext`. The [pinned packages](requirements.txt) are optional.
They are absent from the InkSkim wheel.

```sh
python3.12 -m venv .venv-compare
. .venv-compare/bin/activate
CMAKE_BUILD_PARALLEL_LEVEL=2 python -m pip install .
python -m pip install -r benchmarks/requirements.txt
python -m pip check

export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
FOLDER=./papers
taskset -c 8 python benchmarks/competitors.py "$FOLDER" --rounds 3 > all-readers.json
taskset -c 8 python benchmarks/competitors.py "$FOLDER" --rounds 4 \
  --readers inkskim pymupdf pypdfium2 > repeat.json
```

Choose an available logical CPU. Use completed, trusted PDFs that the
reference can read. The harness does not sandbox libraries. The original
runs used a separate local network and filesystem sandbox.

Each reader has 15 minutes per round. The reference and InkSkim use
12-second limits per file. The other adapters have no per-file deadline.
Use smaller folders when a complete round would exceed that budget.

The default scan takes direct, regular PDF children only. An optional
`--manifest FILE` supplies a fixed order using NUL-terminated absolute
paths within that folder. Keep it private. The harness writes progress
to standard error and aggregate JSON to standard output.
