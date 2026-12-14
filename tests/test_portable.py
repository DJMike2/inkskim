# SPDX-License-Identifier: GPL-2.0-or-later
"""Installed wheel checks that need no system PDF tools."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fixtures_pdf import CATALOG, compressed_page, page, serialize, stream

from inkskim import MAX_BYTES, Reader, native_path, read, read_batch

FIXTURES = Path(__file__).resolve().with_name("fixtures")
PLAIN = FIXTURES / "plain.pdf"
UNICODE = FIXTURES / "unicode.pdf"
TEXT = "🚀漢\n\n"


class WheelTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def test_unicode_filename_and_ordered_recovery(self):
        path = self.root / "Résumé 漢 🚀.pdf"
        path.write_bytes(UNICODE.read_bytes())
        for workers in (1, 2):
            results = read_batch(
                [path, FIXTURES / "corrupt.pdf", PLAIN, path], fallback=False, workers=workers
            )
            self.assertEqual(results[0].preview.data, TEXT.encode())
            self.assertIsNotNone(results[1].error)
            self.assertEqual(
                results[2].preview.text, "First page: April\n\nSecond page: May\n\nThird page: June\n\n"
            )
            self.assertEqual(results[3], results[0])

    def test_cid_fonts_without_a_to_unicode_stream(self):
        # Synthetic Type 0 fonts use character IDs, not Unicode code points.
        for ordering, cid, text in (
            ("CNS1", 661, "中"),
            ("GB1", 4559, "中"),
            ("Japan1", 3284, "日"),
            ("Korea1", 3296, "한"),
        ):
            with self.subTest(collection=ordering):
                pdf = serialize(
                    [
                        CATALOG,
                        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
                        page(4, b"/Font << /F1 5 0 R >>"),
                        stream(b"BT /F1 14 Tf 20 250 Td <%04x> Tj ET" % cid),
                        b"<< /Type /Font /Subtype /Type0 /BaseFont /Test /Encoding /Identity-H "
                        b"/DescendantFonts [6 0 R] >>",
                        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Test /CIDSystemInfo "
                        b"<< /Registry (Adobe) /Ordering (%s) /Supplement 0 >> >>" % ordering.encode(),
                    ]
                )
                path = self.root / "cid.pdf"
                path.write_bytes(pdf)
                self.assertEqual(read(path, fallback=False).strip(), text)

    def test_protocol_bytes(self):
        request = b"relative.pdf\0" + os.fsencode(UNICODE) + b"\0"
        launcher = [sys.executable, "-c", "from inkskim.__main__ import batch; batch()"]
        for command in ([native_path()], launcher):
            reply = subprocess.check_output(command, input=request, timeout=10)
            self.assertEqual(reply, b"PDF1 error\nPDF1 9\n" + TEXT.encode())

    def test_full_pipe_and_paths(self):
        commands = b"BT /F1 0.4 Tf 1 478 Td 0.6 TL\n" + (b"(" + b"A" * 100 + b") Tj T*\n") * 600
        path = self.root / "large.pdf"
        path.write_bytes(compressed_page(commands + b"ET\n"))
        strokes = self.root / "drawing.pdf"
        strokes.write_bytes(compressed_page(b"5 2 m 61 34 l S\n" * 1024))
        with Reader(fallback=False) as reader:
            self.assertEqual(len(reader.extract(path).data), MAX_BYTES)
            self.assertTrue(reader.extract(strokes).drawings_only)
            self.assertEqual(reader.read(UNICODE), TEXT)

    def test_timeout_then_restart(self):
        # Use a real pipe blocked on a silent child on every OS.
        launch = subprocess.Popen

        def sleeper(command, **kwargs):
            return launch([sys.executable, "-c", "import time; time.sleep(30)"], **kwargs)

        with Reader(timeout=0.25, fallback=False) as reader:
            with (
                patch("inkskim._reader.subprocess.Popen", side_effect=sleeper),
                self.assertRaises(TimeoutError),
            ):
                reader.read(PLAIN)
            reader.timeout = 10
            self.assertEqual(reader.read(UNICODE), TEXT)

    def test_cli(self):
        output = subprocess.check_output(
            [
                sys.executable,
                "-m",
                "inkskim",
                "--no-fallback",
                "--json",
                "--threads",
                "2",
                UNICODE,
                PLAIN,
            ],
            timeout=20,
        )
        items = [json.loads(row) for row in output.splitlines()]
        self.assertEqual([item["text"] for item in items], [TEXT, read(PLAIN, fallback=False)])
