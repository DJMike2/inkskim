# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise 40 FlateStream read patterns with six buffer configurations."""

import argparse
import hashlib
import random
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

SIZES = (0, 1, 3, 29, 128, 255, 1024, 4097, 16384, 32768, 65535, 65536, 65537, 99000, 142512, 265000)
CONFIGS = ((), (33100, 140000), (70000, 300000), (0, 0, 1), (33100, 140000, 37), (0, 0, 20000))
REFERENCE = "9267ab5f7a8ca3f349714de84555d61083345ca4595a419ef8bf9193e538d5e8"


def generate(path):
    rng = random.Random(1970)
    with path.open("wb") as out:
        for size in SIZES:
            for raw in (
                rng.randbytes(size),
                (b"BT /F1 12 Tf (Hello) Tj ET\n" * size)[:size],
                bytes(size),
            ):
                for level in (0, 6, 9):
                    data = zlib.compress(raw, level)
                    out.write(struct.pack("<I", len(data)) + data)


def run(exe, path, config=()):
    records = subprocess.check_output([exe.resolve(), path, *map(str, config)], timeout=120)
    if len(records.splitlines()) != len(SIZES) * 9 * 40:
        raise ValueError("Incomplete decoder output")
    return hashlib.sha256(records).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--reference", type=Path, help="Helper linked against original Poppler")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "data"
        generate(path)
        expected = run(args.reference, path) if args.reference else REFERENCE
        for config in CONFIGS:
            if run(args.candidate, path, config) != expected:
                raise ValueError(f"FlateStream output changed for {config}")
    print(f"{len(CONFIGS)} configurations matched {len(SIZES) * 9 * 40} decoder records each")


if __name__ == "__main__":
    main()
