# SPDX-License-Identifier: GPL-2.0-or-later
"""Alternate InkSkim and pdftotext on the same files. Emit aggregate JSON."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from corpus import pdf_children, preview, regular_pdf

import inkskim


def collect(inputs: list[Path]) -> list[Path]:
    paths = []
    for entry in inputs:
        if entry.is_symlink():
            raise ValueError("Choose inputs directly, without symlinks")
        if entry.is_dir():
            paths.extend(pdf_children(entry))
        elif regular_pdf(entry):
            paths.append(entry)
        else:
            raise ValueError("Expected a regular PDF or a directory")
    return [p.absolute() for p in paths]


def reference_hashes(paths):
    return [sha256(preview(path)).digest() for path in paths]


def batch_hashes(paths):
    with inkskim.Reader(fallback=False) as reader:
        return [sha256(reader.extract(path).data).digest() for path in paths]


def trace(paths, folder):
    folder.mkdir(parents=True, exist_ok=False)
    requests = b"".join(os.fsencode(p) + b"\0" for p in paths)
    for command in (
        [
            "valgrind",
            "--tool=callgrind",
            "--compress-strings=no",
            "--compress-pos=no",
            f"--callgrind-out-file={folder / 'calls.out'}",
        ],
        ["strace", "-c", "-e", "pread64", "-o", str(folder / "reads.txt")],
    ):
        subprocess.run(
            [*command, str(inkskim.native_path())], input=requests, stdout=subprocess.DEVNULL, check=True
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+", help="PDF files or nonrecursive directories")
    parser.add_argument(
        "--rounds", type=int, default=4, help="paired runs, alternating which runs first"
    )
    parser.add_argument(
        "--trace", type=Path, help="new directory for separate Callgrind and strace runs"
    )
    args = parser.parse_args()
    paths = collect(args.inputs)
    if not paths or args.rounds <= 0:
        parser.error("supply PDFs and a positive round count")
    times = {"pdftotext": [], "inkskim": []}
    order = []
    reference = None
    variants = [("pdftotext", reference_hashes), ("inkskim", batch_hashes)]
    for i in range(args.rounds):
        for name, run in variants if i % 2 == 0 else reversed(variants):
            start = perf_counter()
            hashes = run(paths)
            elapsed = perf_counter() - start
            if len(hashes) != len(paths):
                raise SystemExit(f"{name} returned {len(hashes)} results for {len(paths)} PDFs")
            if reference is None:
                reference = hashes
            mismatches = [j for j, (a, b) in enumerate(zip(reference, hashes, strict=True)) if a != b]
            if mismatches:
                raise SystemExit(f"Different output at zero-based indices {mismatches}")
            order.append(name)
            times[name].append(elapsed)
    medians = {name: statistics.median(seq) for name, seq in times.items()}
    poppler = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True, check=True)
    print(
        json.dumps(
            {
                "module_version": inkskim.__version__,
                "python": platform.python_version(),
                "os": platform.system(),
                "architecture": platform.machine(),
                "pdftotext": (poppler.stderr or poppler.stdout).splitlines()[0],
                "files": len(paths),
                "matched": len(reference),
                "fallback": False,
                "rounds": args.rounds,
                "order": order,
                "elapsed_seconds": times,
                "median_seconds": medians,
                "reduction_percent": 100 * (1 - medians["inkskim"] / medians["pdftotext"]),
                "speedup": medians["pdftotext"] / medians["inkskim"],
            },
            indent=2,
        ),
        flush=True,
    )
    if args.trace:
        trace(paths, args.trace)


if __name__ == "__main__":
    main()
