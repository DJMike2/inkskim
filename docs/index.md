# Get started with InkSkim

Read the opening text of a PDF to build a search result, suggest a filename or
sort documents by topic. InkSkim gives you up to **three pages** and
**36,000 UTF-8 bytes** per file. It reads existing text. Scanned images need OCR.

## Install

Use Python 3.10 or newer.

```sh
python -m pip install inkskim
```

The published wheels include the PDF engine. They run on Windows x64 and ARM64,
macOS 11+ on Intel and Apple silicon, and Linux with glibc 2.28+ on x86-64 and ARM64.

## Read your first PDF

Save [the sample PDF](https://raw.githubusercontent.com/DJMike2/inkskim/v0.1.0/tests/fixtures/plain.pdf)
as `plain.pdf` in your working directory, or substitute your own path.

```python
import inkskim

text = inkskim.read("plain.pdf")
print(text.strip())
```

The sample produces this text.

```text
First page: April

Second page: May

Third page: June
```

For a quick check from a terminal, run `inkskim plain.pdf`.

## Preview a folder

Put some PDFs in a folder named `papers`. This example prints the first
nonempty line from each file and keeps going if a file fails.

```python
from pathlib import Path
import inkskim

paths = sorted(Path("papers").glob("*.pdf"))
for result in inkskim.read_batch(paths, workers=4):
    if result.preview is None:
        print(result.path.name, result.error)
        continue

    text = result.preview.text.strip()
    first_line = text.splitlines()[0] if text else "(no embedded text)"
    print(result.path.name, first_line)
```

A batch reuses its workers and returns results in the same order as the paths.
Start with the default of one worker for occasional reads. Try four for a folder.

## Choose your next step

| I want to… | Use |
| --- | --- |
| Get a list of strings or keep a reader open | [Python API](api.md) |
| Save one JSON record per PDF | [Command line](cli.md) |
| Understand empty text, warnings or failures | [Troubleshooting](troubleshooting.md) |
| Choose a worker count | [Performance](performance.md) |
