# InkSkim

Fast PDF text previews for Python and the command line. Read the first **three pages**
of each file, up to **36,000 UTF-8 bytes**, with one reusable reader.

[Quickstart](https://djmike2.github.io/inkskim/) · [Python API](https://djmike2.github.io/inkskim/api/) · [Command line](https://djmike2.github.io/inkskim/cli/) · [Performance](https://djmike2.github.io/inkskim/performance/)

## 8 readers · 97 PDFs · 1 logical CPU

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

InkSkim was fastest in all three rounds and matched `pdftotext` byte for byte
on **97/97 previews**, including 10 without text. We tested a development
build on a private collection using Ubuntu 24.04 and an Intel Core i7-14700HX.
The timings include one `pdftotext` process per file. Results vary with the PDFs.
[Method, versions and repeat results](https://github.com/DJMike2/inkskim/blob/main/benchmarks/competition.md)

### On the published Linux wheel

- **232 ms for 97 PDFs** with eight workers, or **418 previews/s**.
  One worker took 951 ms. Each figure is the median of 16 batches.
- **2.41 billion instructions** and **30.9 million calls** for one native
  batch, down **58%** and **75%** from the early prototype in Callgrind.

[0.1.0 test conditions and raw data](https://github.com/DJMike2/inkskim/tree/main/benchmarks)

## Install

```sh
python -m pip install inkskim
```

Python 3.10+ · Windows, macOS 11+ and Linux (glibc 2.28+) · x64 and ARM64.
The wheels include the PDF engine. Image-only scans need separate OCR.

## Read one PDF or a folder

```python
from pathlib import Path
import inkskim

print(inkskim.read("report.pdf"))

for item in inkskim.read_batch(Path("papers").glob("*.pdf"), workers=4):
    if item.preview is None:
        print(item.path, item.error)
    else:
        print(item.path, item.preview.text[:120])
```

A batch reuses workers and preserves input order. Each PDF stays on one worker.
For a terminal preview, run `inkskim report.pdf`.

[Documentation](https://djmike2.github.io/inkskim/) · [Troubleshooting](https://djmike2.github.io/inkskim/troubleshooting/) · [Source](https://github.com/DJMike2/inkskim) · [License and notices](https://github.com/DJMike2/inkskim/blob/main/NOTICE.md)
