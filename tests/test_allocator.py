# SPDX-License-Identifier: GPL-2.0-or-later
import platform
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def supported():
    libc, version = platform.libc_ver()
    return (
        libc == "glibc"
        and tuple(map(int, version.split(".")[:2])) >= (2, 32)
        and platform.machine() in ("aarch64", "x86_64")
        and shutil.which("c++")
    )


@unittest.skipUnless(supported(), "Allocator requires a supported glibc target and C++")
class AllocatorTests(unittest.TestCase):
    def test_allocator_reuse_alignment_and_overflow(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "alloc"
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O2",
                    "-fno-builtin",
                    ROOT / "tests/alloc.cpp",
                    ROOT / "native/alloc.cpp",
                    "-ldl",
                    "-pthread",
                    "-o",
                    exe,
                ],
                check=True,
                timeout=60,
            )
            symbols = subprocess.check_output(["nm", "-D", exe], timeout=10)
            self.assertIn(b" T malloc\n", symbols)
            subprocess.run([exe], check=True, timeout=20)
