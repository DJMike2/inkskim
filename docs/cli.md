# Command line

After [installation](index.md#install), run these commands in a terminal.

## Print the text

```sh
inkskim report.pdf
```

To preview several files, pass their paths in order. InkSkim separates
successful previews with a form feed and sends warnings and errors to stderr.

```sh
inkskim "June report.pdf" invoice.pdf
```

## Save JSON for another program

```sh
inkskim --json --workers 2 report.pdf invoice.pdf > previews.jsonl
```

Each line contains one JSON object, in input order. The command keeps going
if a file fails. For the [sample PDF](index.md#read-your-first-pdf),
`inkskim --json plain.pdf` prints this record.

```json
{"path":"plain.pdf","text":"First page: April\n\nSecond page: May\n\nThird page: June\n\n","bytes":55,"drawings_only":false,"backend":"inkskim","has_warnings":false}
```

A failed record contains `path` and `error`. Check for `error` before reading
`text`. See [preview fields](api.md#preview-fields).

## Options

| Flag | Effect |
| --- | --- |
| `--workers 4` or `--threads 4` | Read up to four PDFs at once. Defaults to one. |
| `--timeout 8` | Give each file eight seconds. Defaults to twelve. |
| `--no-fallback` | Use only the bundled worker. |
| `--json` | Write one JSON object per file. |
| `--help` or `--version` | Show usage or the installed version. |

For a filename beginning with a dash, use `inkskim -- -report.pdf`.

## Exit codes

| Code | Meaning |
| ---: | --- |
| 0 | All files succeeded. Some may have warnings. |
| 1 | One or more files failed. |
| 2 | The arguments were invalid. |

If your shell cannot find `inkskim`, try `python -m inkskim report.pdf`.
