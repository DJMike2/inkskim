# SPDX-License-Identifier: GPL-2.0-or-later
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fixtures_pdf import compressed_page

import inkskim

SAMPLES = Path(__file__).with_name("fixtures")
PLAIN = SAMPLES / "plain.pdf"
UNICODE = SAMPLES / "unicode.pdf"


class ReaderTests(unittest.TestCase):
    def test_limits_and_order(self):
        text = inkskim.read(PLAIN)
        self.assertIn("First page", text)
        self.assertIn("Third page", text)
        self.assertNotIn("Fourth page", text)
        paths = [UNICODE, PLAIN, UNICODE]
        self.assertEqual(inkskim.read_many(iter(paths)), ["🚀漢\n\n", text, "🚀漢\n\n"])
        with self.assertRaises(TypeError):
            inkskim.read_many("one.pdf")
        self.assertEqual(inkskim.read_many([]), [])

    def test_reuse_and_close(self):
        with inkskim.Reader(fallback=False) as reader:
            self.assertIsNone(reader._process)
            first = reader.extract(PLAIN)
            proc = reader._process
            self.assertEqual(first.backend, "inkskim")
            self.assertEqual(first.text.encode(), first.data)
            self.assertEqual(reader.read(UNICODE), "🚀漢\n\n")
            self.assertIs(proc, reader._process)
        self.assertIsNotNone(proc.poll())
        reader.close()
        with self.assertRaises(ValueError):
            reader.read(PLAIN)

    def test_batch_keeps_successes_in_order(self):
        files = [
            PLAIN,
            SAMPLES / "missing.pdf",
            SAMPLES / "AES-256-locked.pdf",
            SAMPLES / "corrupt.pdf",
            UNICODE,
            PLAIN,
        ]
        items = inkskim.read_batch(iter(files))
        self.assertEqual([item.path for item in items], files)
        for index in (0, 4, 5):
            self.assertIsNone(items[index].error)
            self.assertEqual(items[index].preview.backend, "inkskim")
        for index in (1, 2, 3):
            self.assertIsNone(items[index].preview)
            self.assertTrue(items[index].error)
        self.assertEqual(items[0], items[-1])
        self.assertEqual(items[4].preview.text, "🚀漢\n\n")
        with self.assertRaises(FileNotFoundError):
            inkskim.read_many(files)
        self.assertEqual(inkskim.read_batch([]), [])
        with self.assertRaises(TypeError):
            inkskim.read_batch("not a list")

    def test_streamed_batch_and_strict_mode(self):
        def inputs():
            yield SAMPLES / "AES-128.pdf"
            yield UNICODE
            raise OSError("discovery failed")

        with inkskim.Reader(fallback=False) as reader:
            results = reader.extract_many(inputs())
            self.assertTrue(next(results).error)
            self.assertEqual(next(results).preview.text, "🚀漢\n\n")
            with self.assertRaisesRegex(OSError, "discovery failed"):
                next(results)
        with self.assertRaisesRegex(ValueError, "closed"):
            list(reader.extract_many([PLAIN]))

    def test_empty_and_drawing_only_are_distinct(self):
        with tempfile.TemporaryDirectory() as folder, inkskim.Reader() as reader:
            path = Path(folder) / "drawing\n✓.pdf"
            path.write_bytes(compressed_page(b"0 0 m 20 20 l S\n"))
            vectors = reader.extract(path)
            blank = reader.extract(SAMPLES / "blank.pdf")
            self.assertTrue(vectors.drawings_only)
            self.assertFalse(blank.drawings_only)
            self.assertEqual(vectors.data, blank.data)
            self.assertEqual(blank.text, "")

    def test_encryption_and_recovery(self):
        with inkskim.Reader() as reader:
            for name in ("AES-256", "AES-256-R5", "AES-128", "RC4-128"):
                with self.subTest(name=name):
                    answer = reader.extract(SAMPLES / (name + ".pdf"))
                    self.assertEqual(answer.backend, "pdftotext")
                    self.assertIn("Third page", answer.text)
                    with self.assertRaises(inkskim.PDFError):
                        reader.read(SAMPLES / (name + "-locked.pdf"))
            with self.assertRaises(inkskim.PDFError):
                reader.read(SAMPLES / "corrupt.pdf")
            self.assertEqual(reader.extract(PLAIN).backend, "inkskim")
        with inkskim.Reader(fallback=False) as reader:
            with self.assertRaises(inkskim.PDFError):
                reader.read(SAMPLES / "AES-256.pdf")
            self.assertEqual(reader.extract(PLAIN).backend, "inkskim")

    def test_invalid_inputs_rejected_before_launch(self):
        with inkskim.Reader() as reader:
            with self.assertRaises(IsADirectoryError):
                reader.read(SAMPLES)
            with self.assertRaises(FileNotFoundError):
                reader.read(SAMPLES / "gone.pdf")
            with self.assertRaises(ValueError):
                reader.read("file\0next.pdf")
            with self.assertRaises(ValueError):
                reader.read("/dev/null")
            self.assertIsNone(reader._process)
        for t in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                inkskim.Reader(timeout=t)

    def test_cli_help_uses_public_defaults(self):
        result = subprocess.check_output([sys.executable, "-m", "inkskim", "--help"], text=True)
        self.assertIn(f"{inkskim.MAX_PAGES} pages", result)
        self.assertIn(f"{inkskim.MAX_BYTES:,} bytes", result)
        self.assertIn("default 12", result)

    def test_cli(self):
        cmd = [sys.executable, "-m", "inkskim"]
        self.assertEqual(subprocess.check_output(cmd + [UNICODE]), "🚀漢\n\n".encode())
        result = subprocess.run(cmd + ["--json", SAMPLES / "missing.pdf", UNICODE], capture_output=True)
        self.assertEqual(result.returncode, 1)
        first, second = map(json.loads, result.stdout.splitlines())
        self.assertIn("error", first)
        self.assertEqual(second["text"], "🚀漢\n\n")
        self.assertEqual(second["backend"], "inkskim")

    def fake(self, source):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        helper = Path(directory.name) / "helper"
        helper.write_text(f"#!{sys.executable}\nimport sys, time\nsys.stdin.buffer.read(1)\n" + source)
        helper.chmod(0o700)
        return patch("inkskim._reader.native_path", return_value=helper)

    def test_fragmented_response(self):
        script = (
            "for b in b'PDF1 6\\nabc\\ndef'[:13]:\n"
            "    sys.stdout.buffer.write(bytes([b])); sys.stdout.flush(); time.sleep(.002)\n"
        )
        with self.fake(script), inkskim.Reader(fallback=False) as reader:
            self.assertEqual(reader.read(PLAIN), "abc\nde")

    def test_restarts_on_next_file_after_worker_exit(self):
        with inkskim.Reader() as reader:
            for _ in range(3):
                self.assertEqual(reader.extract(PLAIN).backend, "inkskim")
                reader._process.terminate()
                reader._process.wait(timeout=3)
                retried = reader.extract(UNICODE)
                self.assertEqual(retried.backend, "pdftotext")
                self.assertEqual(retried.text, "🚀漢\n\n")
            self.assertEqual(reader.extract(UNICODE).backend, "inkskim")

    def test_two_consecutive_failures_limit_restarts(self):
        with inkskim.Reader() as reader:
            with self.fake("sys.exit(1)") as helper:
                for _ in range(2):
                    self.assertEqual(reader.extract(PLAIN).backend, "pdftotext")
                self.assertEqual(helper.call_count, 2)
            self.assertEqual(reader.extract(PLAIN).backend, "pdftotext")
        with inkskim.Reader() as fresh:
            self.assertEqual(fresh.extract(PLAIN).backend, "inkskim")

    def test_bus_error_changes_only_replacement_worker_environment(self):
        with patch.dict(os.environ):
            os.environ.pop("INKSKIM_DISABLE_MMAP", None)
            with inkskim.Reader() as reader:
                # Simulate the recorded exit status without generating a core file.
                proc = MagicMock(returncode=-signal.SIGBUS)
                proc.stdin.write.side_effect = BrokenPipeError
                reader._process = proc
                self.assertEqual(reader.extract(PLAIN).backend, "pdftotext")
                script = (
                    "import os\nassert os.environ['INKSKIM_DISABLE_MMAP'] == '1'\n"
                    "sys.stdout.buffer.write(b'PDF1 0\\n')"
                )
                with self.fake(script):
                    self.assertEqual(reader.extract(PLAIN).backend, "inkskim")
            self.assertNotIn("INKSKIM_DISABLE_MMAP", os.environ)

    def test_timeout_in_batch_continues_with_new_worker(self):
        with inkskim.Reader(timeout=0.15) as reader:
            results = reader.extract_many([PLAIN, UNICODE])
            with self.fake("time.sleep(15)"):
                self.assertIn("time limit", next(results).error)
            reader.timeout = 12
            self.assertEqual(next(results).preview.backend, "inkskim")

    def test_fallback_respects_spent_deadline(self):
        with inkskim.Reader(timeout=1) as reader, patch.object(reader, "_request", return_value=None):
            with (
                patch("inkskim._reader.monotonic", side_effect=[0.0, 2.0]),
                patch("subprocess.run") as run,
            ):
                with self.assertRaises(TimeoutError):
                    reader.extract(PLAIN)
                run.assert_not_called()

    def test_protocol_failures_and_recovery(self):
        for bad in [
            b"PDF1 36001\n",
            b"PDF1 -1\n",
            b"PDF1 5\nxx",
            b"a" * 17,
            b"PDF1 1\nab",
            b"PDF1 warn error\n",
            b"PDF1 warn 36001\n",
            b"PDF1 warn paths\nx",
        ]:
            with self.subTest(bad=bad), self.fake(f"sys.stdout.buffer.write({bad!r})"):
                with self.assertRaises(inkskim.ReaderError):
                    inkskim.read(PLAIN, fallback=False)
                with inkskim.Reader() as reader:
                    self.assertEqual(reader.extract(PLAIN).backend, "pdftotext")
                    self.assertEqual(reader.extract(UNICODE).backend, "pdftotext")
                    self.assertIsNone(reader._process)

    def test_timeout_reaps_then_restarts(self):
        with inkskim.Reader(timeout=0.15) as reader:
            start = time.monotonic()
            with self.fake("time.sleep(15)"), self.assertRaises(TimeoutError):
                reader.read(PLAIN)
            self.assertLess(time.monotonic() - start, 3)
            self.assertIsNone(reader._process)
            reader.timeout = 12
            self.assertEqual(reader.extract(UNICODE).backend, "inkskim")

    def test_keyboard_interrupt_reaps(self):
        with (
            inkskim.Reader() as reader,
            patch("inkskim._reader._response", side_effect=KeyboardInterrupt),
        ):
            with self.assertRaises(KeyboardInterrupt):
                reader.read(PLAIN)
            self.assertIsNone(reader._process)

    def test_batch_entry_point(self):
        program = Path(sys.executable).with_name("inkskim-batch")
        output = subprocess.check_output([program], input=os.fsencode(UNICODE) + b"\0", timeout=10)
        self.assertEqual(output, b"PDF1 9\n" + "🚀漢\n\n".encode())
