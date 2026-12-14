# SPDX-License-Identifier: GPL-2.0-or-later
"""Command-line previews and raw PDF1 access."""

import argparse
import json
import os
import sys

from . import (
    MAX_BYTES,
    MAX_PAGES,
    BatchResult,
    Reader,
    ReaderError,
    __version__,
    native_path,
)
from ._reader import DEFAULT_TIMEOUT, DEFAULT_WORKERS


def batch() -> None:
    """Run the native PDF1 process and preserve its exit status."""
    executable = native_path()
    if os.name == "nt":
        import subprocess

        raise SystemExit(subprocess.call([executable, *sys.argv[1:]]))
    os.execv(executable, [str(executable), *sys.argv[1:]])


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="inkskim",
        description=f"Preview the first {MAX_PAGES} pages of each PDF (up to {MAX_BYTES:,} bytes).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--json", action="store_true", help="write one JSON object per input file")
    parser.add_argument("--no-fallback", action="store_true", help="disable retries with pdftotext")
    parser.add_argument(
        "--workers",
        "--threads",
        type=int,
        default=DEFAULT_WORKERS,
        metavar="N",
        help="maximum PDFs to read concurrently (default %(default)s)",
    )
    parser.add_argument(
        "--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds per file (default %(default)g)"
    )
    parser.add_argument("files", metavar="PDF", nargs="+")
    args = parser.parse_args()
    try:
        reader = Reader(timeout=args.timeout, fallback=not args.no_fallback, workers=args.workers)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        with reader:
            return _print_batch(reader, args)
    except ReaderError as exc:
        print(f"inkskim: {exc}", file=sys.stderr)
        return 1


def _json_line(item: BatchResult) -> str:
    path = os.fspath(item.path)
    preview = item.preview
    if preview is None:
        return json.dumps({"path": path, "error": item.error})
    return json.dumps(
        {
            "path": path,
            "text": preview.text,
            "bytes": len(preview.data),
            "drawings_only": preview.drawings_only,
            "backend": preview.backend,
            "has_warnings": preview.has_warnings,
        }
    )


def _print_batch(reader: Reader, args: argparse.Namespace) -> int:
    failed = False
    first = True
    for item in reader.extract_many(args.files):
        preview = item.preview
        failed = failed or preview is None
        if args.json:
            print(_json_line(item))
            continue
        if preview is None:
            print(f"inkskim: {item.path}: {item.error}", file=sys.stderr)
            continue
        if preview.has_warnings:
            print(
                f"inkskim: {item.path}: PDF diagnostics reported, preview may be incomplete",
                file=sys.stderr,
            )
        if not first:
            sys.stdout.buffer.write(b"\f")
        sys.stdout.buffer.write(preview.data)
        first = False
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
