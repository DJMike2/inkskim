# SPDX-License-Identifier: GPL-2.0-or-later
"""Reconcile the archived measurements without access to the original PDFs."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "benchmarks" / "data"


def rows(name):
    with (DATA / (name + "-20261212.csv")).open(newline="") as stream:
        return list(csv.DictReader(stream))


def check(value, expected, description):
    if value != expected:
        raise ValueError(f"{description} expected {expected}, got {value}")


def profile(stem, date="20261212"):
    calls = defaultdict(int)
    instructions = defaultdict(int)
    totals = []
    with gzip.open(DATA / f"{stem}-{date}.out.gz", "rt") as trace:
        for line in trace:
            if line.startswith("cfn="):
                callee = line[4:].rstrip()
            elif line.startswith("calls="):
                calls[callee] += int(line.split()[0][6:])
                instructions[callee] += int(next(trace).split()[-1])
            elif line.startswith("totals:"):
                totals.append(int(line.split()[1]))
    check(len(totals), 1, stem + " trace totals")
    calls["TOTAL"] = sum(calls.values())
    instructions["TOTAL"] = totals[0]
    return calls, instructions


def verify_internals():
    measurements = defaultdict(list)
    for series in (1, 2):
        batch = json.loads((DATA / f"internals-batch{series}-20261212.json").read_text())
        check(
            (batch["files"], batch["bytes"], batch["matched_per_run"], batch["paths"]),
            (97, 119_839_954, 97, 8),
            "native parity",
        )
        values = batch["elapsed_ns"]
        check(len(batch["order"]), 10, "rounds")
        for order in batch["order"]:
            check(sorted(order), sorted(values), "worker order")
        for name, elapsed in values.items():
            check(len(elapsed), 10, "samples")
            check(median(elapsed), batch["median_ns"][name], "native median")
            measurements[name].extend(elapsed)
    times = {name: median(samples) / 1e9 for name, samples in measurements.items()}
    print("Native batch medians (s)", {key: round(t, 6) for key, t in times.items()})


def verify_function_profiles():
    by_variant = defaultdict(dict)
    for row in rows("internals-profiles"):
        by_variant[row["variant"]][row["function"]] = (
            int(row["calls"]),
            int(row["inclusive_instructions"]),
        )
    check(sorted(by_variant), ["ppeek", "pstock", "release", "stock", "tuned"], "profile variants")
    for variant, recorded in by_variant.items():
        stem = "wheel-callgrind" if variant == "release" else "internals-" + variant
        calls, instructions = profile(stem)
        if variant == "release":
            check(instructions["TOTAL"], 5_734_319_393, "wheel instructions")
            check(calls["TOTAL"], 122_682_913, "wheel calls")
        for function, numbers in recorded.items():
            check((calls[function], instructions[function]), numbers, f"{variant} {function}")
    for variant, expected in [("stock", 27400), ("tuned", 27402)]:
        lines = (DATA / f"internals-{variant}-reads-20261212.txt").read_text().splitlines()
        check(
            [int(line.split()[3]) for line in lines if line.endswith("pread64")], [expected], "pread64"
        )
    paired = rows("internals-paired")
    check(len(paired), 23, "paired variants")
    for row in paired:
        groups = ("ink", "mixed", "drawing", "other_big", "rest")
        check(
            round(sum(float(row[key]) for key in groups), 8),
            round(float(row["sum_of_medians_s"]), 8),
            "paired timing groups",
        )


def verify_decoder_replay():
    decodes = rows("internals-decodes")
    for key, expected in [("streams", 1532), ("compressed", 29_868_298), ("expanded", 76_773_051)]:
        check(sum(int(row[key]) for row in decodes), expected, key)
    replay = defaultdict(dict)
    for row in rows("internals-replay"):
        replay[row["libdeflate"], int(row["round"])][int(row["phase"])] = int(row["nanoseconds"])
    for version in ("1.19", "1.27"):
        totals = []
        for i in range(12):
            groups = replay[version, i]
            check(sorted(groups), [0, 1, 2], "decoder phases")
            totals.append(sum(groups.values()))
        print(f"Decoder {version} median {median(totals) / 1e6:.3f} ms")


def native_manifest():
    # Keep release metadata independent of the C++ sources and build scripts.
    files = [ROOT / "CMakeLists.txt"]
    files.extend(p for p in (ROOT / "native").rglob("*") if p.is_file())
    return "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT)}\n" for p in sorted(files)
    ).encode()


def verify_order(run, names, cycles, label):
    rotations = [names[i:] + names[:i] for i in range(len(names))]
    order = [seq for rotation in rotations for seq in (rotation, rotation[::-1])] * cycles
    check(run["order"], order, label + " rotations")
    check(sorted(run["elapsed_ns"]), sorted(map(str, names)), label + " variants")
    for name, times in run["elapsed_ns"].items():
        check(len(times), len(order), name + " runs")
        check(median(times), run["median_ns"][name], name + " median")


def verify_batch(stem, names, cycles, date="20261212"):
    batch = json.loads((DATA / f"{stem}-{date}.json").read_text())
    check(
        (batch["files"], batch["bytes"], batch["matched_per_run"], batch["paths"]),
        (97, 119_839_954, 97, 8),
        stem + " parity",
    )
    verify_order(batch, names, cycles, stem)

    calls, instructions = profile(stem + "-callgrind", date)
    check(calls["TOTAL"], batch["callgrind"]["calls"], stem + " calls")
    check(instructions["TOTAL"], batch["callgrind"]["instructions"], stem + " instructions")
    lines = (DATA / f"{stem}-strace-{date}.txt").read_text().splitlines()
    for name, count in batch["strace"].items():
        check([int(line.split()[3]) for line in lines if line.endswith(" " + name)], [count], name)
    print(
        f"{stem.capitalize()} batch medians (s)",
        {k: round(t / 1e9, 6) for k, t in batch["median_ns"].items()},
    )
    return batch


def verify_competitors(stem, build, reader, expected, rounds):
    run = json.loads((DATA / f"{stem}-20261213.json").read_text())
    check((run["files"], run["bytes"], run["cores"]), (97, 119_839_954, [8]), "comparison corpus")
    check(run["worker_sha256"], build["executable_sha256"], "comparison worker")
    check(run["reader_sha256"], reader, "comparison client")
    check(
        (run["pages"], run["byte_limit"], run["pythonhashseed"]), (3, 36_000, 0), "comparison settings"
    )
    readers = run["readers"]
    check(set(readers), expected, "comparison readers")
    check(len(run["order"]), rounds, "comparison rounds")
    for order in run["order"]:
        check(sorted(order), sorted(readers), "comparison order")
    for name, row in readers.items():
        for clock in ("wall_s", "cpu_s"):
            check(len(row[clock]), rounds, name + " samples")
            check(median(row[clock]), row["median_" + clock], name + " " + clock)
        check(len(row["counts"]), rounds, name + " coverage samples")
        check(row["unstable_files"], 0, name + " files that changed across rounds")
        sample = row["counts"][0]
        check(row["counts"], [sample] * rounds, name + " repeated output counts")
        check(sample["different_from_first"], 0, name + " first round")
        check((sample["errors"], sample["nonempty"]), (0, 87), name + " text coverage")
        check(0 <= sample["exact"] <= sample["compact"] <= 97, True, name + " agreement")
        if name in ("pdftotext", "inkskim"):
            check(sample["exact"], 97, name + " parity")
    print("Reader comparison verified", len(readers), "readers ×", rounds, "rounds")


def verify_timings(run, stem):
    check((run["files"], run["bytes"], run["matched_per_run"]), (97, 119_839_954, 97), "parallel parity")
    check((run["warnings"], run["drawings_only"]), (1, 8), "parallel diagnostics")
    counts = [1, 2, 4, 8]
    verify_order(run, counts, 2, stem)
    check(sorted(run["cpu_seconds"]), list(map(str, counts)), "worker counts")
    for count, values in run["cpu_seconds"].items():
        check(len(values), len(run["order"]), count + " worker samples")
        check(median(values), run["median_cpu_seconds"][count], count + " worker CPU median")


def verify_scaling(stem, worker_sha256=None):
    run = json.loads((DATA / f"{stem}-20261213.json").read_text())
    if worker_sha256 is not None:
        check(run["worker_sha256"], worker_sha256, "parallel worker")
    verify_timings(run, stem)
    for count in (1, 2, 4, 8):
        peaks = [row["pss_kib"] for row in run["memory"] if row["workers"] == count]
        check(len(peaks), 5, "memory samples")
        check(median(peaks), run["median_peak_pss_kib"][str(count)], "median peak PSS")
    print(
        stem.capitalize(),
        "batch medians (ms)",
        {w: round(t / 1e6, 2) for w, t in run["median_ns"].items()},
    )
    return run


def verify_bundled(check_current):
    batch = verify_batch("bundled", ["release", "indexed", "before", "fixed"], 1)
    manifest = (DATA / "bundled-sources-20261212.txt").read_bytes()
    check(hashlib.sha256(manifest).hexdigest(), batch["build"]["manifest_sha256"], "bundled manifest")
    peaks = batch["packed_max_rss_kib"]
    for padding in ("0", "4", "16", "64"):
        for variant in ("before", "fixed"):
            check(len(peaks[padding][variant]), 3, "memory measurements")

    cleanup = verify_batch("cleanup", ["before", "cleaned"], 2)
    check(cleanup["before_sha256"], batch["build"]["executable_sha256"], "cleanup baseline")
    names = ["before", "reliable"]
    recovery = verify_batch("reliability", names, 4, date="20261213")
    check(recovery["before_sha256"], cleanup["build"]["executable_sha256"], "reliability baseline")
    check(recovery["warnings"], {"reliable": 1}, "diagnostic flags")
    client = recovery["client"]
    for mode, cycles, counts in (("normal", 4, [0, 0]), ("after_exit", 2, [97, 1])):
        run = client[mode]
        check(run["order"], [names, names[::-1]] * cycles, mode + " order")
        check(run["fallbacks_per_run"], dict(zip(names, counts, strict=True)), mode + " fallback")
        for name in names:
            times = run["elapsed_ns"][name]
            check(len(times), 2 * cycles, mode + " runs")
            check(median(times), run["median_ns"][name], mode + " " + name + " median")
    shortlist = {"pdftotext", "inkskim", "pymupdf", "pypdfium2"}
    full = shortlist | {"pypdf", "pdf_oxide", "pdfminer.six", "pdfplumber"}
    verify_competitors("competitors", recovery["build"], client["reader_sha256"]["reliable"], full, 3)
    audit = verify_batch("audit", ["before", "audited"], 2, date="20261213")
    check(audit["before_sha256"], recovery["build"]["executable_sha256"], "audit baseline")
    check(audit["warnings"], {"before": 1, "audited": 1}, "audit diagnostics")
    verify_competitors("repeat", audit["build"], audit["reader_sha256"], shortlist, 4)
    previous = verify_scaling("parallel", audit["build"]["executable_sha256"])
    review = verify_batch("review", ["before", "reviewed"], 2, date="20261213")
    check(review["before_sha256"], audit["build"]["executable_sha256"], "review baseline")
    check(review["warnings"], {"before": 1, "reviewed": 1}, "review diagnostics")
    current = verify_scaling("review-scaling", review["build"]["executable_sha256"])
    check(current["manifest_sha256"], review["build"]["manifest_sha256"], "review sources")
    check(current["client_sha256"]["_reader.py"], review["reader_sha256"], "review reader")
    paired = current["paired"]
    check(paired["previous_worker_sha256"], previous["worker_sha256"], "previous worker")
    check(paired["previous_client_sha256"], previous["client_sha256"], "previous client")
    check(paired["matched_per_run"], 97, "paired preview parity")
    verify_order(paired, ["1-previous", "1-reviewed", "8-previous", "8-reviewed"], 2, "paired")
    verify_checkout(current, check_current)


def verify_checkout(current, check_current):
    # Adding repository links changed the build manifest after the timed runs.
    package = json.loads((DATA / "package-20261213.json").read_text())
    check(package["worker_sha256"], current["worker_sha256"], "packaged worker")
    check(package["client_sha256"], current["client_sha256"], "packaged Python files")
    check(
        (package["files"], package["matched_per_run"], package["workers"]),
        (97, 97, [1, 4]),
        "package parity",
    )
    portable = verify_scaling("portable")
    paired = portable["paired"]
    check(paired["previous_worker_sha256"], package["worker_sha256"], "previous Linux worker")
    check(paired["previous_client_sha256"], package["client_sha256"], "previous Linux client")
    check(paired["matched_per_run"], 97, "portable preview parity")
    verify_order(paired, ["1-previous", "1-portable", "8-previous", "8-portable"], 2, "portable")
    standalone = json.loads((DATA / "standalone-20261214.json").read_text())
    check(standalone["client_sha256"], portable["client_sha256"], "standalone client")
    check((standalone["files"], standalone["bytes"]), (97, 119_839_954), "standalone corpus")
    check(
        standalone["runs"],
        [
            dict(system_data=data, workers=w, matched=97, warnings=1, drawings_only=8)
            for data in (True, False)
            for w in (1, 2, 4, 8)
        ],
        "standalone parity",
    )
    release = json.loads((DATA / "pypi-20261215.json").read_text())
    check(release["manifest_sha256"], standalone["manifest_sha256"], "published source manifest")
    check(release["scaling"]["client_sha256"], standalone["client_sha256"], "published Python files")
    verify_timings(release["scaling"], "PyPI")
    verify_comparison(release["serial"])
    check(release["serial"]["files"], release["scaling"]["files"], "PyPI corpus size")
    calls, instructions = profile("pypi-callgrind", "20261215")
    check(calls["TOTAL"], release["callgrind"]["calls"], "PyPI calls")
    check(instructions["TOTAL"], release["callgrind"]["instructions"], "PyPI instructions")
    trace = (DATA / "pypi-strace-20261215.txt").read_text().splitlines()
    counts = {
        fields[-1]: int(fields[3])
        for fields in map(str.split, trace)
        if fields and fields[-1] in {"total", "mmap", "pread64"}
    }
    check(counts.pop("total"), release["strace"]["syscalls"], "PyPI system calls")
    for name in ("mmap", "pread64"):
        check(counts[name], release["strace"][name], "PyPI " + name)

    client_hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT / "src/inkskim").glob("*.py")
    }
    matches = (
        hashlib.sha256(native_manifest()).hexdigest() == release["native_sha256"]
        and client_hashes == release["scaling"]["client_sha256"]
    )
    if check_current:
        check(matches, True, "working tree matches latest measured sources")
    print("Working tree matches latest measured sources", matches)


def verify_archived_sources():
    for label, manifest in (("0.1.0", "native-0.1.0-sha256.txt"), ("development", "native-sha256.txt")):
        snapshot = ROOT / "benchmarks" / "archive" / label
        for line in (DATA / manifest).read_text().splitlines():
            digest, path = line.split()
            check(hashlib.sha256((snapshot / path).read_bytes()).hexdigest(), digest, f"{label} {path}")


def verify_comparison(measurements):
    times = measurements["elapsed_seconds"]
    medians = {name: median(seq) for name, seq in times.items()}
    check(medians, measurements["median_seconds"], "medians")
    check(measurements["files"], measurements["matched"], "output parity")
    for name, values in times.items():
        check(len(values), measurements["order"].count(name), "run order")
        check(len(values), measurements["rounds"], "round count")
    check(medians["pdftotext"] / medians["inkskim"], measurements["speedup"], "speedup")
    check(
        100 * (1 - medians["inkskim"] / medians["pdftotext"]),
        measurements["reduction_percent"],
        "time reduction",
    )


def verify_preparation():
    values = defaultdict(list)
    repeats = defaultdict(list)
    for row in rows("preparation"):
        key = (int(row["series"]), row["reader"])
        values[key].append(float(row["empty_cache_seconds"]))
        repeats[key].append(float(row["repeat_seconds"]))
        check(int(row["repeat_hits"]), 193, "repeat hits")
    check(sum(map(len, values.values())), 30, "preparation runs")
    for series, a, b in [(1, "original", "first"), (2, "first", "second"), (3, "second", "third")]:
        stat = mean if series == 1 else median
        before, after = stat(values[series, a]), stat(values[series, b])
        print(
            f"Pass {series}   {before:.5f} s → {after:.5f} s    {100 * (1 - after / before):.2f}% less time"
        )
    check(round(median(repeats[3, "second"]), 5), 0.11375, "previous cached median")
    check(round(median(repeats[3, "third"]), 5), 0.105, "updated cached median")
    groups = rows("pdf-groups")
    check(sum(int(row["files"]) for row in groups), 97, "PDF groups")
    for variant, expected in [("previous", 1.9751), ("updated", 0.9543)]:
        check(
            round(sum(float(row[f"{variant}_sum_of_medians_seconds"]) for row in groups), 4),
            expected,
            "sum of group medians",
        )


def verify_preparation_profiles():
    functions = rows("pdf-functions")
    check(len(functions), 1385, "function groups")
    trials = rows("instruction-trials")
    for prefix, group in [("94 PDFs", "other_94"), ("3 ink PDFs", "ink_3")]:
        for name, trial in [("previous", trials[0]), ("updated", trials[-1])]:
            for metric, label in [("instructions", "self instructions"), ("calls", "calls")]:
                column = f"{prefix} {name} {label}"
                check(
                    sum(int(row[column]) for row in functions), int(trial[f"{group}_{metric}"]), column
                )

    lines = (DATA / "wheel-reads-20261212.txt").read_text().splitlines()
    reads = [line.split()[3] for line in lines if line.endswith("pread64")]
    check(reads, [rows("reads")[-1]["pread64_calls"]], "positioned reads")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-current",
        action="store_true",
        help="Require the current native sources and Python package to match the latest run",
    )
    args = parser.parse_args()
    verify_archived_sources()
    verify_comparison(json.loads((DATA / "python-20261212.json").read_text()))
    verify_preparation()
    verify_preparation_profiles()
    verify_function_profiles()
    verify_decoder_replay()
    verify_internals()
    verify_bundled(args.check_current)
    print("All recorded counts and source fingerprints reconcile.")


if __name__ == "__main__":
    main()
