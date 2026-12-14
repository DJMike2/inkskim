# SPDX-License-Identifier: GPL-2.0-or-later
"""Check both implementations of the ASCII prefix scan and of the byte searches against oracles."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("c++"), "C++ compiler required for native scan tests")
class ScanTests(unittest.TestCase):
    def test_every_byte_at_each_position_including_vector_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "scan"
            for options in ([], ["-DINKSKIM_SCALAR"]):
                with self.subTest(options=options):
                    subprocess.run(
                        [
                            "c++",
                            "-std=c++17",
                            "-O2",
                            "-I",
                            ROOT / "native",
                            *options,
                            ROOT / "tests" / "scan.cpp",
                            "-o",
                            binary,
                        ],
                        check=True,
                        timeout=60,
                    )
                    subprocess.run([binary], check=True, timeout=20)
