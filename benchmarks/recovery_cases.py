# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare recovery of damaged, generated documents. No input discovery."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from corpus import preview, text_reply
from packed_cases import document


def cases(seed):
    data = document(seed)
    # Exercise truncation, missing optional data and incomplete trailers.
    # Keep the modifications independent so every case has a stable index.
    for end in (
        8,
        len(data) // 3,
        len(data) // 2,
        data.index(b"11 0 obj"),
        data.index(b"12 0 obj"),
        data.index(b"startxref"),
        -4,
        -1,
    ):
        yield data[:end]
    for token in (b"/Root", b"/Type /XRef", b"/Type /ObjStm", b"/Subtype /Form"):
        if token not in data:
            raise ValueError("Missing fixture field")
        yield data.replace(token, b" " * len(token), 1)


def reference(path):
    try:
        return text_reply(preview(path, timeout=10))
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:  # Only a document-open error is expected.
            raise
        return b"PDF1 error\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker", type=Path, nargs="+")
    parser.add_argument("--seeds", type=int, default=150)
    parser.add_argument(
        "--diagnostics", action="store_true", help="Request and count warnings on recovered previews"
    )
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("Supply a positive number of seeds")
    matches = rejected = 0
    with tempfile.TemporaryDirectory() as tmp:
        inputs, expected = [], []
        for seed in range(args.seeds):
            for data in cases(seed):
                path = Path(tmp) / f"{len(inputs)}.pdf"
                path.write_bytes(data)
                inputs.append(os.fsencode(path) + b"\0")
                reply = reference(path)
                expected.append(reply)
                if reply == b"PDF1 error\n":
                    rejected += 1
                else:
                    matches += 1
        if not matches or not rejected:
            raise ValueError("Expected both successes and rejections")
        requests = b"".join(inputs)
        flags = ["--diagnostics"] if args.diagnostics else []
        for i, worker in enumerate(args.worker):
            result = subprocess.check_output([worker.resolve(), *flags], input=requests, timeout=120)
            position = warnings = 0
            for j, reply in enumerate(expected):
                # The warning flag can prefix a successful byte count, never an error.
                if (
                    args.diagnostics
                    and reply != b"PDF1 error\n"
                    and result.startswith(b"PDF1 warn ", position)
                ):
                    reply = b"PDF1 warn " + reply[5:]
                    warnings += 1
                if not result.startswith(reply, position):
                    raise ValueError(f"Worker {i} disagreed with reference at case {j}")
                position += len(reply)
            if position != len(result):
                raise ValueError(f"Worker {i} returned trailing output")
            report = f"Worker {i} matched {matches} previews and {rejected} rejections"
            print(f"{report} ({warnings} warnings)" if args.diagnostics else report)


if __name__ == "__main__":
    main()
