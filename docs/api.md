# Python API

[Install and try the sample PDF](index.md) · [Command line](cli.md) · [Troubleshooting](troubleshooting.md)

```python
import inkskim

text = inkskim.read("report.pdf")
print(text[:200])
```

## Choose a function

| Goal | Call | What happens on a file error |
| --- | --- | --- |
| Read one PDF as a string | `inkskim.read(path)` | Raises an exception |
| Collect a list of strings | `inkskim.read_many(paths)` | Raises on the first error in input order |
| Get a result for every file | `inkskim.read_batch(paths)` | Returns the error alongside the path |
| Process a large folder incrementally | `reader.extract_many(paths)` | Yields the error alongside the path |

Use strings or `pathlib.Path` objects. Relative paths start in your current
working directory. Pass an iterable of paths for batches, even for one item.
The reader accepts regular files regardless of extension.

## Batch results

```python
import inkskim

files = ["invoice.pdf", "report.pdf"]
for item in inkskim.read_batch(files, workers=2):
    if item.preview is None:
        print(item.path, item.error)
    else:
        print(item.path, item.preview.text[:200])
```

Each `BatchResult` holds the original `path` and either a `preview` or an
`error` string. The unused field is `None`. An empty preview is a successful
read. Order and duplicates are preserved. Empty batches start no workers.

For files you expect to succeed, use `texts = inkskim.read_many(files)`.
Each entry in `texts` is already a string.

## Options

| Keyword | Default | When to change it |
| --- | --- | --- |
| `workers` | `1` | Read multiple files concurrently. Available on batch functions and `Reader`. |
| `timeout` | `12` | Set a positive, finite number of seconds per file. |
| `fallback` | `True` | Set to `False` to use only the bundled engine. |

### Parallel batches

Workers start on demand. Each handles a whole PDF in a separate native
process. More workers can speed up a folder, but a single PDF always uses one.
Try `workers=4` first and [compare the results](performance.md).

Any positive integer is accepted. Booleans, zero, negatives and non-integers
raise `ValueError`. High counts need more CPU, memory, processes and open files.
Windows also uses a helper thread per process for pipe I/O.

## Large folders

Keep a `Reader` open to reuse processes across batches. Consume the iterator
inside the `with` block so the workers stay available.

```python
from pathlib import Path
import inkskim

with inkskim.Reader(workers=4, timeout=8) as reader:
    for item in reader.extract_many(Path("papers").glob("*.pdf")):
        if item.preview is None:
            print(item.path, item.error)
        elif item.preview.has_warnings:
            print(item.path, "Check the preview for missing text")
        else:
            print(item.path, len(item.preview.data))
```

For individual files, `reader.read(path)` returns a string and
`reader.extract(path)` returns a `Preview`. Both raise on file errors.

- Use one caller and one active batch per reader. You can change
  `reader.timeout` and `reader.fallback` between batches.
- Only the caller advances the input. Parallel readers can queue up to
  twice the worker count for generators and eight times for lists or tuples.
- Closing a reader cancels queued work and waits for active reads, even after
  an early exit. Calling `close()` twice is safe. Reuse after closing raises `ValueError`.

## Preview fields

| Field | Meaning |
| --- | --- |
| `text` | UTF-8 text with line breaks. Invalid or incomplete characters become U+FFFD. |
| `data` | Raw bytes, including trailing whitespace |
| `backend` | `"inkskim"` or `"pdftotext"` |
| `has_warnings` | The worker reported a diagnostic or the fallback wrote to stderr. |
| `drawings_only` | Every sampled page passed the vector drawing check. A false value is inconclusive. |

## Operational limits

`MAX_PAGES` is 3. `MAX_BYTES` is 36,000 across those pages combined.
Use `preview.text.strip()` to check for visible text. An image-only scan can
produce an empty string. See [empty previews and warnings](troubleshooting.md).

The byte cap applies to the returned preview. Decoding may need more memory,
and fallback output is collected before clipping. The worker runs with your
permissions and has no sandbox. The client makes no network requests, though
a path can refer to a network drive.

## PDF1 wire protocol

Calling from another language? Use the [native worker protocol](protocol.md)
through `inkskim-batch` or the executable at `inkskim.native_path()`.
