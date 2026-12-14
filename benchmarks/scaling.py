# SPDX-License-Identifier: GPL-2.0-or-later
"""Time the installed Python batch API, including worker startup and shutdown."""

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from corpus import preview, select_files
from timing import cpu_seconds, run_order

import inkskim


def measure(paths, counts, cycles):
    expected = inkskim.read_batch(paths, fallback=False)
    for i, (path, item) in enumerate(zip(paths, expected, strict=True)):
        if item.path != path or item.preview is None or item.preview.backend != "inkskim":
            raise ValueError(f"Native extraction failed at index {i}")
        if item.preview.data != preview(path, timeout=60):
            raise ValueError(f"Reference mismatch at index {i}")

    order = run_order(counts, cycles)
    elapsed = {w: [] for w in counts}
    cpu = {w: [] for w in counts}
    for index, sequence in enumerate([counts, *order]):
        for workers in sequence:
            cpu_start = cpu_seconds()
            start = perf_counter_ns()
            batch = inkskim.read_batch(paths, workers=workers, fallback=False)
            wall_ns = perf_counter_ns() - start
            spent = cpu_seconds() - cpu_start
            if batch != expected:
                raise ValueError(f"Result or ordering changed with {workers} workers")
            if index:  # Exclude the first warm-up batch per setting.
                elapsed[workers].append(wall_ns)
                cpu[workers].append(spent)

    package = Path(inkskim.__file__).parent
    return {
        "files": len(paths),
        "bytes": sum(path.stat().st_size for path in paths),
        "matched_per_run": len(expected),
        "warnings": sum(item.preview.has_warnings for item in expected),
        "drawings_only": sum(item.preview.drawings_only for item in expected),
        "python": platform.python_version(),
        "cpus": sorted(os.sched_getaffinity(0)),
        "worker_sha256": hashlib.sha256(inkskim.native_path().read_bytes()).hexdigest(),
        "client_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(package.glob("*.py"))
        },
        "order": order,
        "elapsed_ns": elapsed,
        "median_ns": {w: median(times) for w, times in elapsed.items()},
        "cpu_seconds": cpu,
        "median_cpu_seconds": {w: median(times) for w, times in cpu.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4, 8])
    parser.add_argument("--cycles", type=int, default=2)
    args = parser.parse_args()
    if min(args.workers) < 1 or len(set(args.workers)) != len(args.workers) or args.cycles < 1:
        parser.error("Choose distinct positive worker counts and a positive cycle count")
    paths = select_files(args.folder, args.manifest)
    print(json.dumps(measure(paths, args.workers, args.cycles), indent=2))


if __name__ == "__main__":
    main()
