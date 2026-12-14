# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure peak RSS on a packed catalog padded with legal whitespace."""

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from packed_cases import document, packed_reply


def peak(worker, path, expected):
    run = subprocess.run(
        ["/usr/bin/time", "-f", "%M", worker.resolve()],
        input=os.fsencode(path) + b"\0",
        capture_output=True,
        check=True,
        timeout=30,
    )
    if run.stdout != expected:
        raise ValueError("Packed stream text changed")
    return int(run.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker", type=Path)
    parser.add_argument("--before", type=Path, help="An older worker for comparison")
    args = parser.parse_args()
    workers = {"fixed": args.worker}
    if args.before:
        workers = {"before": args.before, **workers}
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "packed.pdf"
        for padding in (0, 4, 16, 64):
            path.write_bytes(document(5, padding=padding << 20))
            expected = packed_reply(path)
            row = {"bytes": path.stat().st_size}
            for name, exe in workers.items():
                row[name] = [peak(exe, path, expected) for _ in range(3)]
            results[padding] = row
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
