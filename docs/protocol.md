# Native worker protocol

Use `inkskim-batch` or the executable returned by `inkskim.native_path()`.
The raw worker processes one request at a time without retries. The parallel
setting belongs to the Python client and the `inkskim` CLI.

1. Write an absolute path followed by NUL. Use UTF-8 on Windows and
   filesystem bytes on Linux and macOS. Flush after each request.
2. Read a header through LF and consume its complete payload.
3. Send the next request or close stdin to exit.

| Header | Payload | Meaning |
| --- | --- | --- |
| `PDF1 123` | Exactly 123 bytes | Decimal length 0–36,000, no trailing delimiter |
| `PDF1 paths` | None | Drawing-only preview |
| `PDF1 error` | None | Document rejected |

Python requests `--diagnostics`. Raw callers can opt in with
`inkskim-batch --diagnostics`. Flagged successes then use
`PDF1 warn 123` or `PDF1 warn paths` with the same payload rules.

Headers and bodies may arrive in fragments. Read by byte count even
when text contains newlines. The client rejects oversized packets,
malformed lengths and premature EOF. Send only regular files.

See the [operational limits](api.md#operational-limits) before processing untrusted files.
