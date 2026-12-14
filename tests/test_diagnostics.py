# SPDX-License-Identifier: GPL-2.0-or-later
"""A recoverable PDF problem should retain text and flag the affected request."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fixtures_pdf import compressed_page

import inkskim

PLAIN = Path(__file__).resolve().with_name("fixtures") / "plain.pdf"


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.damaged = Path(folder.name) / "damaged.pdf"
        # Preserve all offsets while losing the contents of just the second page.
        pdf = PLAIN.read_bytes()
        start, end = pdf.index(b"7 0 obj"), pdf.index(b"8 0 obj")
        self.damaged.write_bytes(pdf[:start] + bytes(end - start) + pdf[end:])

    def test_partial_preview_and_clean_next_file(self):
        with inkskim.Reader(fallback=False) as reader:
            for _ in range(2):
                partial = reader.extract(self.damaged)
                self.assertTrue(partial.has_warnings)
                self.assertIn("First page", partial.text)
                self.assertNotIn("Second page", partial.text)
                self.assertIn("Third page", partial.text)
                self.assertFalse(reader.extract(PLAIN).has_warnings)
        with patch("inkskim._reader.native_path", return_value="/bin/false"):
            fallback = inkskim.read_batch([self.damaged, PLAIN])
        self.assertEqual(fallback[0].preview.backend, "pdftotext")
        self.assertTrue(fallback[0].preview.has_warnings)
        self.assertEqual(fallback[0].preview.data, partial.data)
        self.assertFalse(fallback[1].preview.has_warnings)

    def test_empty_damaged_stream_has_warning(self):
        pdf = compressed_page(b"BT /F1 12 Tf 10 420 Td (Ordinary invoice) Tj ET")
        start, end = pdf.index(b"stream\n") + 7, pdf.index(b"\nendstream")
        self.damaged.write_bytes(pdf[:start] + bytes(end - start) + pdf[end:])
        with inkskim.Reader(fallback=False) as reader:
            result = reader.extract(self.damaged)
            self.assertEqual(result.data, b"")
            self.assertTrue(result.has_warnings)
            self.assertFalse(result.drawings_only)

    def test_raw_worker_unchanged_unless_requested(self):
        request = os.fsencode(self.damaged) + b"\0"
        raw = subprocess.check_output([inkskim.native_path()], input=request, timeout=10)
        flagged = subprocess.check_output(
            [inkskim.native_path(), "--diagnostics"], input=request, timeout=10
        )
        self.assertRegex(raw, rb"^PDF1 [0-9]+\n")
        self.assertEqual(flagged, b"PDF1 warn " + raw[5:])

    def test_cli_plain_and_json(self):
        cmd = [sys.executable, "-m", "inkskim", "--no-fallback"]
        raw = subprocess.run([*cmd, self.damaged], check=True, capture_output=True, timeout=10)
        self.assertIn(b"Third page", raw.stdout)
        self.assertIn(b"may be incomplete", raw.stderr)
        lines = subprocess.check_output([*cmd, "--json", self.damaged, PLAIN], timeout=10)
        first, second = map(json.loads, lines.splitlines())
        self.assertTrue(first["has_warnings"])
        self.assertFalse(second["has_warnings"])
        self.assertEqual(first["text"].encode(), raw.stdout)
