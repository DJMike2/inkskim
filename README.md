# InkSkim

Preview the first **three pages** of a PDF from Python or the command line.
InkSkim returns up to **36,000 UTF-8 bytes** of embedded text per file.
In our [Linux benchmark](#published-linux-wheel), eight workers previewed **97 PDFs in 232 ms**.

[Quickstart](https://djmike2.github.io/inkskim/) · [Compare readers](#benchmarks) · [Python API](https://djmike2.github.io/inkskim/api/) · [Command line](https://djmike2.github.io/inkskim/cli/) · [PyPI](https://pypi.org/project/inkskim/)

## Install

```sh
python -m pip install inkskim
```

Use **Python 3.10+** on Windows, macOS 11+ or Linux (glibc 2.28+).
The x64 and ARM64 wheels include the PDF engine and require no compiler
or separate Poppler installation.

## Preview one PDF

Save the [four-page sample](https://raw.githubusercontent.com/DJMike2/inkskim/v0.1.1/tests/fixtures/plain.pdf)
as `plain.pdf`, or use the path to your own file.

```python
import inkskim

text = inkskim.read("plain.pdf")
print(text.strip())
```

The sample prints April, May and June. July is on page four, outside the preview.

## Read a folder

Put a few PDFs in a folder named `papers`. This example prints the first
120 characters of each preview and keeps going if a file fails.

```python
from pathlib import Path
import inkskim

paths = sorted(Path("papers").glob("*.pdf"))
for item in inkskim.read_batch(paths, workers=4):
    if item.preview is None:
        print(item.path, item.error)
        continue
    if item.preview.has_warnings:
        print(item.path, "Preview may be incomplete")
    print(item.path, item.preview.text.strip()[:120] or "(empty preview)")
```

The default is **one worker**. Set `workers` to a positive integer to read
several files at once. Each PDF stays on one worker, and results arrive
in input order.

## Benchmarks

### 8 readers · 97 PDFs · 1 logical CPU

InkSkim was fastest in all three rounds and matched `pdftotext` byte for
byte on **97/97 previews**, including ten without text.

| Reader | Median (s) | Range (s) | CPU (s) | ms/PDF | PDFs/s | Time vs InkSkim |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **InkSkim** | **0.933** | **0.221–0.956** | **0.930** | **9.62** | **104.00** | **1.00×** |
| PyMuPDF | 2.888 | 1.361–5.669 | 2.887 | 29.77 | 33.59 | 3.10× |
| pypdfium2 | 2.988 | 0.710–2.995 | 2.987 | 30.80 | 32.46 | 3.20× |
| pypdf | 6.781 | 6.713–28.004 | 6.780 | 69.91 | 14.30 | 7.27× |
| pdftotext | 10.759 | 2.684–12.377 | 10.566 | 110.92 | 9.02 | 11.53× |
| pdf_oxide | 12.521 | 2.989–12.522 | 12.518 | 129.09 | 7.75 | 13.42× |
| pdfminer.six | 36.800 | 24.895–106.837 | 36.794 | 379.38 | 2.64 | 39.45× |
| pdfplumber | 149.093 | 127.057–151.315 | 149.046 | 1537.04 | 0.65 | 159.85× |

We tested a development build on a private collection using Ubuntu 24.04
and an Intel Core i7-14700HX. The `pdftotext` timings include starting
a process per file. [Method, versions and repeat results](https://github.com/DJMike2/inkskim/blob/main/benchmarks/competition.md)

### Published Linux wheel

In a separate test on the same files, **InkSkim 0.1.0** took **232 ms**
with eight workers (**418 PDFs/s**) and **951 ms** with one.
Both figures are medians of 16 batches.

Callgrind recorded **2.41 billion instructions** and **30.9 million calls**
for one native batch, down **58%** and **75%** from the early prototype.

[Compare worker counts](https://djmike2.github.io/inkskim/performance/) · [Time your own folder](https://djmike2.github.io/inkskim/performance/#time-your-own-folder) · [Raw measurements](https://github.com/DJMike2/inkskim/tree/main/benchmarks)

## Choose a batch method

- Use `inkskim.read_many(paths)` for a **list of strings**. It raises on the first file error.
- Use `inkskim.read_batch(paths)` for **one result per file**, each with a path
  and either a preview or an error.
- For **large folders**, [open a `Reader`](https://djmike2.github.io/inkskim/api/#large-folders)
  and use `reader.extract_many(paths)` to stream results and reuse workers across batches.

## Command line

Print a preview or save one JSON record per file, including failures.

```sh
inkskim plain.pdf
inkskim --json --workers 2 report.pdf invoice.pdf > previews.jsonl
```

The default timeout is **12 seconds per file**. Change it with `--timeout 30`
or `timeout=30` in Python. See [CLI options and exit codes](https://djmike2.github.io/inkskim/cli/).

## Limits and troubleshooting

- **Image-only pages need OCR.** A successful preview can be empty.
- If the bundled worker rejects a PDF, InkSkim can retry with the optional
  system `pdftotext` command. Disable retries with `fallback=False` or `--no-fallback`.
- **Wait for downloads to finish.** On Linux and macOS,
  [a file that shrinks during a read](https://djmike2.github.io/inkskim/troubleshooting/#a-download-is-still-in-progress)
  can stop the worker.

[Missing text and warnings](https://djmike2.github.io/inkskim/troubleshooting/) · [Operational limits](https://djmike2.github.io/inkskim/api/#operational-limits) · [Build from source](https://djmike2.github.io/inkskim/build/)

## License

InkSkim ships under GPL v2 or GPL v3 and includes MIT-licensed components.
See the [licenses and redistribution notes](https://github.com/DJMike2/inkskim/blob/main/NOTICE.md).
