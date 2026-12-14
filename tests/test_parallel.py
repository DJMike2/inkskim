# SPDX-License-Identifier: GPL-2.0-or-later
"""Concurrency limits, ordering and worker lifetimes for batch previews."""

import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import inkskim

FIXTURES = Path(__file__).with_name("fixtures")
PLAIN = FIXTURES / "plain.pdf"
UNICODE = FIXTURES / "unicode.pdf"
MISSING = FIXTURES / "missing.pdf"


class ParallelTests(unittest.TestCase):
    def test_default_and_one_skip_the_thread_pool(self):
        with patch("concurrent.futures.ThreadPoolExecutor") as executor:
            expected = inkskim.read_batch([PLAIN, UNICODE])
            self.assertEqual(inkskim.read_batch([PLAIN, UNICODE], workers=1), expected)
            self.assertEqual(inkskim.read_many([PLAIN]), [expected[0].preview.text])
            executor.assert_not_called()

    def test_bad_worker_counts_fail_even_with_no_input(self):
        for count in (0, -1, False, True, 2.5, "4", None):
            with self.subTest(count=count):
                for call in (inkskim.read_batch, inkskim.read_many):
                    with self.assertRaisesRegex(ValueError, "positive integer"):
                        call([], workers=count)
                with self.assertRaisesRegex(ValueError, "positive integer"):
                    inkskim.Reader(workers=count)

    def test_counts_are_maxima_and_not_restricted_to_powers_of_two(self):
        with patch("subprocess.Popen", wraps=subprocess.Popen) as spawn:
            self.assertEqual(inkskim.read_batch([], workers=9999), [])
            spawn.assert_not_called()
            with inkskim.Reader(workers=9999, fallback=False) as reader:
                self.assertTrue(next(reader.extract_many([PLAIN])).preview.text)
            self.assertEqual(spawn.call_count, 1)
        paths = [PLAIN, UNICODE, PLAIN]
        self.assertEqual(inkskim.read_many(iter(paths), workers=17), inkskim.read_many(paths))

    def test_three_isolated_processes_reused_and_reaped(self):
        original = inkskim.Reader._request
        barrier = threading.Barrier(3, timeout=10)
        visits = {}
        lock = threading.Lock()

        def request(reader, path, deadline):
            result = original(reader, path, deadline)
            with lock:
                visits.setdefault(threading.get_ident(), []).append(reader._process)
            # Force all three to be active at the same time without relying on timings.
            barrier.wait()
            return result

        paths = [UNICODE, PLAIN, UNICODE]
        expected = inkskim.read_batch(paths)
        with patch.object(inkskim.Reader, "_request", request):
            with inkskim.Reader(workers=3, fallback=False) as reader:
                for _ in range(2):
                    self.assertEqual(list(reader.extract_many(iter(paths))), expected)
                self.assertEqual(len(visits), 3)
                processes = {proc for group in visits.values() for proc in group}
                self.assertEqual(len(processes), 3)
                self.assertTrue(all(len(v) == 2 and v[0] is v[1] for v in visits.values()))
                self.assertTrue(all(p.poll() is None for p in processes))
        self.assertTrue(all(p.poll() is not None for p in processes))
        reader.close()
        with self.assertRaisesRegex(ValueError, "closed"):
            list(reader.extract_many(paths))

    def test_mixed_outcomes_retain_order_and_fallback(self):
        paths = [PLAIN, MISSING, FIXTURES / "AES-128.pdf", FIXTURES / "corrupt.pdf", UNICODE, PLAIN]
        for fallback in (False, True):
            expected = inkskim.read_batch(paths, fallback=fallback)
            self.assertEqual(inkskim.read_batch(iter(paths), workers=3, fallback=fallback), expected)
        with self.assertRaises(FileNotFoundError):
            inkskim.read_many([PLAIN, MISSING, FIXTURES], workers=3)
        with self.assertRaises(TypeError):
            inkskim.read_batch("file.pdf", workers=4)

    def test_reused_workers_follow_reader_settings_between_batches(self):
        encrypted = FIXTURES / "AES-128.pdf"
        with inkskim.Reader(workers=2) as reader:
            self.assertEqual(reader.extract(encrypted).backend, "pdftotext")
            reader.fallback = False
            self.assertTrue(all(item.error for item in reader.extract_many([encrypted] * 4)))
            reader.fallback = True
            self.assertEqual(reader.extract(encrypted).backend, "pdftotext")

            # A fixed clock lets the test inspect the deadline without sleeping.
            reader.timeout = 3
            with (
                patch("inkskim._reader.monotonic", return_value=100),
                patch.object(inkskim.Reader, "_request", return_value=None) as request,
                patch("inkskim._reader._fallback") as fallback,
            ):
                reader.extract(PLAIN)
                request.assert_called_once_with(PLAIN.absolute(), 103)
                fallback.assert_called_once_with(PLAIN.absolute(), 103)

    def test_streaming_is_bounded_and_reaps_on_early_exit(self):
        consumed = []

        def inputs():
            while len(consumed) < 20:
                self.assertIs(threading.current_thread(), threading.main_thread())
                consumed.append(PLAIN)
                yield PLAIN

        with inkskim.Reader(workers=2, fallback=False) as reader:
            results = reader.extract_many(inputs())
            self.assertTrue(next(results).preview.text)
            self.assertLessEqual(len(consumed), 4)
            children = list(reader._pool._readers)
        self.assertTrue(children)
        self.assertTrue(all(child._closed and child._process is None for child in children))
        results.close()

    def test_iteration_errors_follow_the_preceding_results(self):
        def paths():
            yield PLAIN
            yield UNICODE
            raise OSError("discovery failed")

        with inkskim.Reader(workers=3) as reader:
            results = reader.extract_many(paths())
            self.assertEqual(next(results).path, PLAIN)
            self.assertEqual(next(results).path, UNICODE)
            with self.assertRaisesRegex(OSError, "discovery failed"):
                next(results)

    def test_cli_worker_options_and_invalid_counts(self):
        cli = [sys.executable, "-m", "inkskim"]
        inputs = ["--json", PLAIN, MISSING, UNICODE, PLAIN]
        expected = subprocess.run(cli + inputs, capture_output=True, timeout=15)
        self.assertEqual(expected.returncode, 1)
        for flag in ("--threads", "--workers"):
            result = subprocess.run(cli + [flag, "3", *inputs], capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, expected.stdout)
            self.assertEqual(len(list(map(json.loads, result.stdout.splitlines()))), 4)
        for count in ("-1", "0", "1.5"):
            bad = subprocess.run(cli + ["--workers", count, PLAIN], capture_output=True, timeout=10)
            self.assertEqual(bad.returncode, 2)
            self.assertIn(b"--workers", bad.stderr)
            self.assertNotIn(b"Traceback", bad.stderr)
