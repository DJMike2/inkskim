# SPDX-License-Identifier: GPL-2.0-or-later
"""Time native PDF1 workers and check all response bytes and statuses."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from statistics import median

from corpus import preview, select_files
from timing import run_order


def check_output(output, expected, *, warnings=None):
    headers = []
    position = 0
    for index, data in enumerate(expected):
        end = output.find(b"\n", position)
        header = output[position:end]
        position = end + 1
        if warnings is not None and header.startswith(b"PDF1 warn "):
            warnings.append(index)
            header = b"PDF1 " + header[10:]
        if end < 0 or (header != b"PDF1 %d" % len(data) and not (header == b"PDF1 paths" and not data)):
            raise ValueError(f"Bad response at index {index}")
        if output[position : position + len(data)] != data:
            raise ValueError(f"Text changed at index {index}")
        headers.append(header)
        position += len(data)
    if position != len(output):
        raise ValueError("Trailing bytes")
    return headers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--manifest", type=Path, help="NUL-terminated absolute paths inside folder")
    parser.add_argument("--worker", action="append", required=True, metavar="NAME=EXECUTABLE")
    parser.add_argument(
        "--diagnostics",
        action="append",
        default=[],
        metavar="NAME",
        help="Request warning flags from this worker and verify them across runs",
    )
    parser.add_argument(
        "--library-dir",
        action="append",
        default=[],
        metavar="NAME=DIRECTORY",
        help="Select private libraries for just this worker",
    )
    parser.add_argument("--cycles", type=int, default=1, help="Each cycle runs two rotations per worker")
    args = parser.parse_args()

    def named_paths(items):
        paths = {}
        for item in items:
            name, _, value = item.partition("=")
            if not name or not value or name in paths:
                parser.error("Use distinct names and nonempty paths in NAME=PATH")
            paths[name] = value
        return paths

    workers = named_paths(args.worker)
    libraries = named_paths(args.library_dir)
    if (libraries.keys() | set(args.diagnostics)) - workers.keys() or args.cycles <= 0:
        parser.error("Check worker names, library names and cycle count")
    files = select_files(args.folder, args.manifest)
    requests = b"".join(os.fsencode(f) + b"\0" for f in files)
    expected = [preview(f, timeout=60) for f in files]
    names = list(workers)
    elapsed = {name: [] for name in names}
    warnings = {}
    headers = None
    order = run_order(names, args.cycles)
    for sequence in order:
        for name in sequence:
            env = os.environ.copy()
            if name in libraries:
                env["LD_LIBRARY_PATH"] = str(Path(libraries[name]).resolve())
            command = [workers[name]]
            flagged = None
            if name in args.diagnostics:
                command.append("--diagnostics")
                flagged = []
            start = time.perf_counter_ns()
            data = subprocess.check_output(
                command, input=requests, env=env, timeout=120, stderr=subprocess.DEVNULL
            )
            elapsed[name].append(time.perf_counter_ns() - start)
            current = check_output(data, expected, warnings=flagged)
            if flagged is not None and warnings.setdefault(name, flagged) != flagged:
                raise ValueError(f"Diagnostics changed between runs for {name}")
            if headers is not None and headers != current:
                raise ValueError(f"Drawing classification changed for {name}")
            headers = current
    result = {
        "files": len(files),
        "bytes": sum(f.stat().st_size for f in files),
        "matched_per_run": len(expected),
        "paths": headers.count(b"PDF1 paths"),
        "order": order,
        "elapsed_ns": elapsed,
        "median_ns": {name: median(values) for name, values in elapsed.items()},
    }
    if warnings:
        result["warnings"] = {name: len(values) for name, values in warnings.items()}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
