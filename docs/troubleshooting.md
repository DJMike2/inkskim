# Troubleshooting

Start with `inkskim --json report.pdf`. Look at `error`, `text`, `has_warnings`
and `backend` to decide what to try next.

## The preview is empty

An empty string means the reader finished but found no text to return.
Try selecting a few words on the first three pages in a PDF viewer.

- If the words are part of a scanned image, use OCR.
- If text starts on page four, use a full-document reader.
- If you can select the words but the preview is incomplete, check
  [character maps](#missing-or-incorrect-characters) and any warnings.

A true `drawings_only` flag means all sampled pages passed a strict check for
vector drawings. A false flag alone cannot tell you whether a page is a scan.

## Missing or incorrect characters

A preview can end with the replacement character `�` if the byte limit
cuts through a UTF-8 character. Use `preview.data` to inspect the original bytes.

For missing Chinese, Japanese or Korean text, the worker includes Adobe-CNS1,
Adobe-GB1, Adobe-Japan1 and Adobe-Korea1 character tables. Some fonts also
need external mappings. Before starting InkSkim, set `INKSKIM_POPPLER_DATA`
to a Poppler data directory containing `cMap` and `cidToUnicode`.
Installed tables take precedence over the built-in tables.

## The preview has a warning

`has_warnings=True` means the reader reported a problem but still returned
a preview. For example, a damaged PDF may yield text from only some pages.
Check the source before relying on the result. A warning can accompany
correct text, and some missing text produces no warning.

## The fallback failed

The bundled engine handles normal previews. If it rejects a file, InkSkim
can retry with the optional `pdftotext` command on your PATH. That command
ships in `poppler-utils` on Ubuntu. Check availability with `pdftotext -v`.

For environments without the command, use `fallback=False` in Python or
`--no-fallback` in the terminal. InkSkim does not prompt for passwords.

```python
import inkskim

try:
    text = inkskim.read("report.pdf", fallback=False)
except inkskim.ReaderError as error:
    print("Worker failed", error)
except inkskim.PDFError as error:
    print("PDF could not be read", error)
except OSError as error:
    print("File access or timeout", error)
```

`ReaderError` is a subclass of `PDFError`, so catch it first.
For batches, `read_batch` and `extract_many` turn per-file `PDFError`,
`OSError` and `ValueError` exceptions into [results](api.md#batch-results).
Invalid options, input iterator errors and interrupts still propagate.

## A file timed out

Increase the per-file budget with `timeout=30` or `--timeout 30`. The default
is 12 seconds. The clock starts after file validation. Both attempts share
the budget. Queueing, operating system stalls and cleanup can add time.

| Event | What happens next |
| --- | --- |
| Rejected PDF | With fallback enabled, retry the file using `pdftotext`. |
| Worker launch or communication failure | Try the fallback if enabled. The next file can start a new worker. |
| Two consecutive worker failures with fallback enabled | That worker uses `pdftotext` for the rest of the reader's lifetime. A valid reply, even a rejection, resets the count before this threshold. |
| Timeout | Stop the affected process and report `TimeoutError`. The next file can still run. |
| Interrupt while waiting | Stop the worker and propagate the interrupt. |

The fallback runs `pdftotext -f 1 -l 3 -nopgbrk -eol unix FILE -`.
A successful fallback sets `backend` to `"pdftotext"`.

## A download is still in progress

Wait for the download to finish. On Linux and macOS, shrinking a file
while the worker has it mapped can stop the worker. To avoid mapping,
set this variable before starting the worker.

```sh
INKSKIM_DISABLE_MMAP=1 inkskim --json incoming.pdf
```

Any value, including `0`, turns on positioned reads. Unset the variable to
restore mapping. After a `SIGBUS`, that reader uses positioned reads for
replacement workers. Windows already uses positioned reads.

Neither mode detects active downloads or guarantees a consistent snapshot
if another program edits the file during extraction.
