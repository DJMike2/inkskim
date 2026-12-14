# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare local text previews on one corpus. Only aggregate metrics leave the harness."""

import argparse
import json
import logging
import os
import platform
import statistics
import subprocess
import sys
import time
import unicodedata
from contextlib import closing, nullcontext
from hashlib import sha256
from importlib.metadata import version
from itertools import islice
from pathlib import Path

from corpus import preview, select_files
from timing import cpu_seconds

REFERENCE = "pdftotext"
READERS = (
    REFERENCE,
    "inkskim",
    "pymupdf",
    "pypdfium2",
    "pdf_oxide",
    "pypdf",
    "pdfminer.six",
    "pdfplumber",
)


def adapter(name):
    """Import only the selected reader, before the clock starts."""
    if name == REFERENCE:
        return nullcontext(), preview
    if name == "inkskim":
        import inkskim

        reader = inkskim.Reader(fallback=False)
        return reader, lambda path: reader.extract(path).data
    if name == "pymupdf":
        import pymupdf

        def read(path):
            with pymupdf.open(path) as pdf:
                return "".join(pdf[i].get_text("text") for i in range(min(3, len(pdf))))
    elif name == "pypdfium2":
        import pypdfium2

        def read(path):
            chunks = []
            with pypdfium2.PdfDocument(path) as pdf:
                for i in range(min(3, len(pdf))):
                    with closing(pdf[i]) as page, closing(page.get_textpage()) as text:
                        chunks.append(text.get_text_bounded())
            return "".join(chunks)
    elif name == "pdf_oxide":
        from pdf_oxide import PdfDocument

        def read(path):
            pdf = PdfDocument(str(path))
            return "".join(pdf.extract_text(i) for i in range(min(3, pdf.page_count())))
    elif name == "pypdf":
        from pypdf import PdfReader

        def read(path):
            with path.open("rb") as stream:
                pdf = PdfReader(stream)
                return "".join(page.extract_text() for page in islice(pdf.pages, 3))
    elif name == "pdfminer.six":
        from pdfminer.high_level import extract_text

        def read(path):
            return extract_text(path, maxpages=3)
    elif name == "pdfplumber":
        import pdfplumber

        def read(path):
            with pdfplumber.open(path, pages=[1, 2, 3]) as pdf:
                return "".join(page.extract_text() for page in pdf.pages)
    else:
        raise ValueError("unknown reader")
    return nullcontext(), lambda path: read(path).encode("utf-8")[:36_000]


def signature(data):
    if data is None:
        return None
    decoded = data.decode("utf-8", "replace")
    compact = "".join(unicodedata.normalize("NFKC", decoded).split())
    return [sha256(data).hexdigest(), sha256(compact.encode()).hexdigest(), len(compact)]


def child(name):
    logging.disable(logging.CRITICAL)
    paths = [Path(p) for p in json.load(sys.stdin)]
    manager, read = adapter(name)
    if name == REFERENCE:
        tool = subprocess.run([name, "-v"], check=True, capture_output=True, text=True)
        release = tool.stderr.splitlines()[0].split()[-1]
    else:
        release = version(name)
    results = []
    cpu_start = cpu_seconds()
    start = time.perf_counter()
    with manager:
        for path in paths:
            try:
                results.append(read(path))
            except Exception:
                # A failed extraction is neither a blank document nor a match.
                results.append(None)
    elapsed = time.perf_counter() - start
    spent = cpu_seconds() - cpu_start
    print(
        json.dumps(
            {
                "wall_s": elapsed,
                "cpu_s": spent,
                "version": release,
                "samples": [signature(data) for data in results],
            }
        )
    )


def summarize(samples, reference):
    if len(samples) != len(reference):
        raise ValueError("Incomplete run")
    return {
        "errors": samples.count(None),
        "nonempty": sum(bool(item and item[2]) for item in samples),
        "exact": sum(item == ref for item, ref in zip(samples, reference, strict=True)),
        "compact": sum(
            bool(item and item[1] == ref[1]) for item, ref in zip(samples, reference, strict=True)
        ),
        "compact_chars": sum(item[2] for item in samples if item),
    }


def compare(files, names, rounds):
    report = {
        "files": len(files),
        "bytes": sum(p.stat().st_size for p in files),
        "python": platform.python_version(),
        "cores": sorted(os.sched_getaffinity(0)),
        "order": [],
        "readers": {},
    }
    reference = None
    baseline = {}
    changed = {name: set() for name in names}
    paths_json = json.dumps([str(path) for path in files])
    for round_index in range(rounds):
        offset = round_index * len(names) // rounds
        order = names[offset:] + names[:offset]
        if round_index % 2:
            order.reverse()
        report["order"].append(order)
        for name in order:
            result = subprocess.run(
                [sys.executable, __file__, "--child", name],
                input=paths_json,
                capture_output=True,
                text=True,
                timeout=900,
                check=True,
            )
            row = json.loads(result.stdout)
            samples = row.pop("samples")
            if len(samples) != len(files):
                raise ValueError(f"Incomplete results from {name}")
            if reference is None:
                if name != REFERENCE or None in samples:
                    raise ValueError("All reference files must be readable")
                reference = samples
            original = baseline.setdefault(name, samples)
            differences = {i for i, (a, b) in enumerate(zip(samples, original, strict=True)) if a != b}
            if name == REFERENCE and differences:
                raise ValueError("Reference output changed across runs")
            changed[name].update(differences)
            saved = report["readers"].setdefault(
                name,
                {
                    "version": row["version"],
                    "wall_s": [],
                    "cpu_s": [],
                    "counts": [],
                },
            )
            counts = summarize(samples, reference)
            counts["different_from_first"] = len(differences)
            saved["counts"].append(counts)
            saved["unstable_files"] = len(changed[name])
            for key in ("wall_s", "cpu_s"):
                saved[key].append(row[key])
            print(
                f"Round {round_index + 1} {name} {row['wall_s']:.3f}s {counts}",
                file=sys.stderr,
                flush=True,
            )
    for row in report["readers"].values():
        for key in ("wall_s", "cpu_s"):
            row["median_" + key] = statistics.median(row[key])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--readers", nargs="+", choices=READERS[1:], default=READERS[1:])
    parser.add_argument("--child", choices=READERS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        child(args.child)
        return
    if not args.folder or args.rounds < 1 or len(set(args.readers)) != len(args.readers):
        parser.error("Supply a folder, positive rounds and distinct reader names")
    paths = select_files(args.folder, args.manifest)
    print(json.dumps(compare(paths, [REFERENCE, *args.readers], args.rounds), indent=2))


if __name__ == "__main__":
    main()
