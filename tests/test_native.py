# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the packaged PDF1 executable against Poppler's reference CLI."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from fixtures_pdf import compressed_page, highlighted_table, image_page

from inkskim import native_path

TOOL = native_path()
SYSTEM = "pdftotext"
FIXTURES = Path(__file__).with_name("fixtures")


class NativeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def worker(self, paths):
        packet = b"".join(os.fsencode(path) + b"\0" for path in paths)
        return subprocess.check_output([TOOL], input=packet, timeout=10)

    def reference(self, path):
        return subprocess.check_output([SYSTEM, "-nopgbrk", "-f", "1", "-l", "3", path, "-"], timeout=10)

    def test_drawing_and_text_protocol(self):
        caption = b"BT /F1 14 Tf 30 320 Td (Visible) Tj ET\n"
        strokes = b"5 2 m 61 34 l S\n" * 1024
        cases = [
            (compressed_page(strokes), True),
            (compressed_page(caption + strokes), False),
            (compressed_page(strokes, caption), False),
            (compressed_page(caption, strokes), False),
            (compressed_page(strokes * 150 + caption), False),
            (image_page(), False),
        ]
        requests = []
        replies = []
        for index, (document, drawing) in enumerate(cases):
            target = self.root / f"sample ü\n{index}.pdf"
            target.write_bytes(document)
            requests.append(target)
            data = self.reference(target)[:36_000]
            if index in (1, 2, 3, 4):
                self.assertIn(b"Visible", data)
            else:
                self.assertEqual(data, b"")
            replies.append(b"PDF1 paths\n" if drawing else b"PDF1 %d\n" % len(data) + data)
        self.assertEqual(self.worker(requests), b"".join(replies))

    def test_graphics_inside_text_and_image_data(self):
        commands = b"10 20 m 11 21 l 12 22 l 13 23 l S"
        curves = b"0 4 m " + b"1 0 2 3 5 8 c " * 6 + b"h f\n"
        literal = b"BT /F1 8 Tf 20 250 Td (literal \\(" + commands + b"\\)) Tj ET\n"
        array = b"BT /F1 8 Tf 20 120 Td [<%s> (done)] TJ ET\n" % commands.hex().encode()
        embedded = b"BI /W %d /H 1 /BPC 8 /CS /G ID " % len(commands) + commands + b" EI\n"
        page = b"\n".join(
            [
                curves * 600,
                (commands + b"\n") * 2000,
                b"q 0 0 m 90 0 l 90 90 l 0 90 l W n Q",
                b"%" + commands,
                literal,
                embedded,
                array,
            ]
        )
        self.assert_output(compressed_page(page), b"literal", commands, b"done")

    def test_font_lookup_while_interpreting_page(self):
        body = b"BT /F1 16 Tf 64 320 Td (Alpha) Tj " + b" " * 4096 + b"0 -40 Td (Omega) Tj ET"
        self.assert_output(compressed_page(body, packed_font=True), b"Alpha", b"Omega")

    def test_highlighted_table_on_packed_page(self):
        self.assert_output(highlighted_table(), b"Month", b"Total", b"April", b"123")

    def test_ink_appearance_with_packed_font_or_empty_coordinates(self):
        body = b"BT /F1 9 Tf 33 302 Td (Main) Tj ET"
        ink = b"BT /F1 9 Tf 44 118 Td (Comment) Tj ET"
        for options in ({"packed_font": True}, {"points": b"[]"}):
            with self.subTest(options=options):
                self.assert_output(compressed_page(body, ink, **options), b"Main", b"Comment")
        self.assert_output(compressed_page(b"", ink, points=b"[]"), b"Comment")

    def test_isolated_drawings_nested_groups_and_text(self):
        lines = b"0 0 m\n" + b"2 3 l\n" * 30 + b"S\n"
        group = b"q\n" + lines + b"Q\n"
        text = b"BT /F1 10 Tf 20 150 Td (Text inside q and Q) Tj ET\n"
        nested = b"q\n" + group + text + lines + b"Q\n"
        final = b"BT /F1 10 Tf 20 300 Td (After drawing) Tj ET\n"
        self.assert_output(
            compressed_page(group * 500 + nested + final), b"Text inside q and Q", b"After drawing"
        )

    def test_repeated_xobject_keeps_image_page_text_and_form_text(self):
        calls = b"q 1 0 0 1 10 10 cm /X Do Q\n" * 100
        text = b"BT /F1 12 Tf 20 200 Td (Still here) Tj ET\n"
        image = (
            b"\xff",
            b"/Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8",
        )
        self.assert_output(compressed_page(calls + text, xobject=image), b"Still here")
        form = (
            b"BT /F1 12 Tf 20 100 Td (From form) Tj ET\n",
            b"/Subtype /Form /BBox [0 0 500 400] /Resources << /Font << /F1 5 0 R >> >>",
        )
        self.assert_output(compressed_page(calls + text, xobject=form), b"Still here", b"From form")

    def test_small_unicode_maps_do_not_leak_across_documents(self):
        commands = b"BT /F1 12 Tf 20 200 Td (A) Tj ET\n"
        mapping = (
            b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            b"/CMapName /Preview def /CMapType 2 def\n"
            b"1 begincodespacerange <00> <FF> endcodespacerange\n"
            b"1 beginbfchar <41> <%04X> endbfchar\nendcmap end end\n"
        )
        requests = expected = b""
        for index, char in enumerate("ΩЖΩ"):
            path = self.root / f"map-{index}.pdf"
            path.write_bytes(compressed_page(commands, unicode_map=mapping % ord(char)))
            requests += os.fsencode(path) + b"\0"
            data = self.reference(path)
            self.assertIn(char.encode(), data)
            expected += b"PDF1 %d\n" % len(data) + data
        self.assertEqual(subprocess.check_output([TOOL], input=requests, timeout=10), expected)
        # A small compressed map can expand beyond the speculative limit.
        self.assert_output(
            compressed_page(commands, unicode_map=b" " * 70000 + mapping % ord("Ω")), "Ω".encode()
        )

    def assert_output(self, sample, *snippets):
        target = self.root / "test.pdf"
        target.write_bytes(sample)
        data = self.reference(target)[:36_000]
        for snippet in snippets:
            self.assertIn(snippet, data)
        self.assertEqual(self.worker([target]), b"PDF1 %d\n" % len(data) + data)

    def test_error_and_relative_path_do_not_desynchronize_the_next_result(self):
        encrypted = os.fsencode(FIXTURES / "AES-256.pdf")
        plain = os.fsencode(FIXTURES / "unicode.pdf")
        requests = b"not-absolute\0" + encrypted + b"\0" + plain + b"\0"
        output = subprocess.check_output([TOOL], input=requests, timeout=10)
        self.assertEqual(output, b"PDF1 error\nPDF1 error\nPDF1 9\n" + "🚀漢\n\n".encode())

    def test_byte_limit(self):
        # A narrow font and many lines keep the text inside the page.
        commands = (
            b"BT /F1 0.4 Tf 1 478 Td 0.6 TL\n" + (b"(" + b"A" * 100 + b") Tj T*\n") * 600 + b"ET\n"
        )
        path = self.root / "long.pdf"
        path.write_bytes(compressed_page(commands))
        raw = self.reference(path)
        self.assertGreater(len(raw), 36_000)
        self.assert_output(path.read_bytes(), b"AAAA")
