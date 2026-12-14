# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression tests for strict corpus selection and worker comparisons."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "benchmarks"), *sys.path]):
    from compare_workers import check_output
    from competitors import compare, signature, summarize
    from corpus import preview, select_files


class BenchmarkTests(unittest.TestCase):
    def test_text_agreement_excludes_failures_and_keeps_word_order(self):
        expected = list(map(signature, [b"", b"one two", b"fi", b"one two"]))
        samples = list(map(signature, [None, b"one\ntwo", "ﬁ".encode(), b"two one"]))
        result = summarize(samples, expected)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["exact"], 0)
        self.assertEqual(result["compact"], 2)
        self.assertEqual(result["nonempty"], 3)
        with self.assertRaises(ValueError):
            summarize(samples[:-1], expected)

    def test_competitor_report_contains_only_aggregates(self):
        samples = ROOT / "tests/fixtures"
        with tempfile.TemporaryDirectory() as tmp:
            # A private-looking path must stay out of all public results.
            path = Path(tmp) / "secret document.pdf"
            path.write_bytes((samples / "plain.pdf").read_bytes())
            with patch.object(sys, "stderr", io.StringIO()) as progress:
                result = compare([path], ["pdftotext", "inkskim"], 2)
            public_output = progress.getvalue() + str(result)
            self.assertNotIn(str(path), public_output)
            self.assertNotIn(signature(preview(path))[0], public_output)
            self.assertNotIn("samples", str(result))
            candidate = result["readers"]["inkskim"]
            self.assertEqual(candidate["unstable_files"], 0)
            self.assertEqual([r["exact"] for r in candidate["counts"]], [1, 1])

    def test_failed_reference_stops_competition(self):
        with self.assertRaisesRegex(ValueError, "reference files"):
            compare([ROOT / "tests/fixtures/corrupt.pdf"], ["pdftotext", "inkskim"], 1)

    def test_response_bytes_and_status(self):
        self.assertEqual(check_output(b"PDF1 1\nxPDF1 paths\n", [b"x", b""]), [b"PDF1 1", b"PDF1 paths"])
        for reply in (
            b"",
            b"PDF1 error\n",
            b"PDF1 paths\n",
            b"PDF1 1\n",
            b"PDF1 1\ny",
            b"PDF1 2\nx",
            b"PDF1 1\nx\n",
            b"PDF1 1",
        ):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                check_output(reply, [b"x"])

    def test_manifest_stays_in_selected_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "input"
            folder.mkdir()
            one, two = folder / "one.PDF", folder / "two\nname.pdf"
            other, link = root / "outside.pdf", folder / "alias.pdf"
            manifest = root / "manifest"
            for f in (one, two, other):
                f.touch()
            link.symlink_to(other)
            self.assertEqual(select_files(folder), [one, two])

            def record(path):
                return os.fsencode(path) + b"\0"

            manifest.write_bytes(record(two) + record(one))
            self.assertEqual(select_files(folder, manifest), [two, one])
            for content in (
                b"",
                record(other),
                record(link),
                record(one) * 2,
                record(folder / ".." / "outside.pdf"),
                record("one.PDF"),
                record(one)[:-1],
                record(folder / "missing.pdf"),
            ):
                manifest.write_bytes(content)
                with self.assertRaises(ValueError):
                    select_files(folder, manifest)

    def test_optional_diagnostics_only_change_headers(self):
        data = b"PDF1 warn 0\nPDF1 warn paths\nPDF1 10\nPDF1 warn "
        flags = []
        expected = [b"", b"", b"PDF1 warn "]
        self.assertEqual(
            check_output(data, expected, warnings=flags), [b"PDF1 0", b"PDF1 paths", b"PDF1 10"]
        )
        self.assertEqual(flags, [0, 1])
        with self.assertRaises(ValueError):
            check_output(data, expected)

    def test_reference_error_must_not_become_an_empty_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "bad.pdf").write_bytes(b"not a document")
            result = subprocess.run(
                [
                    sys.executable,
                    ROOT / "benchmarks/compare_workers.py",
                    folder,
                    "--worker",
                    "candidate=/bin/true",
                ],
                capture_output=True,
                timeout=20,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"pdftotext", result.stderr)
            self.assertEqual(result.stdout, b"")

    def test_worker_exit_and_error_fail_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "input.pdf").write_bytes((ROOT / "tests/fixtures/plain.pdf").read_bytes())
            exe = folder / "worker"
            for command in ("exit 1", 'echo "PDF1 error"', 'echo "PDF1 paths"'):
                exe.write_text("#!/bin/sh\n" + command + "\n")
                exe.chmod(0o700)
                p = subprocess.run(
                    [
                        sys.executable,
                        ROOT / "benchmarks/compare_workers.py",
                        folder,
                        "--worker",
                        f"test={exe}",
                    ],
                    capture_output=True,
                    timeout=20,
                )
                self.assertNotEqual(p.returncode, 0)
                self.assertEqual(p.stdout, b"")
