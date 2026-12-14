# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared inputs and independent reference output for the preview benchmarks."""

import os
import subprocess
from pathlib import Path


def regular_pdf(path):
    return path.suffix.lower() == ".pdf" and not path.is_symlink() and path.is_file()


def pdf_children(folder):
    return sorted(p for p in folder.iterdir() if regular_pdf(p))


def select_files(folder, manifest=None):
    """Read only direct regular PDF children. A manifest preserves the original order."""
    if folder.is_symlink():
        raise ValueError("Choose a directory directly, without a symlink")
    root = folder.resolve(strict=True)
    if manifest is None:
        files = pdf_children(root)
    else:
        if manifest.is_symlink() or not manifest.is_file():
            raise ValueError("Expected a regular manifest file")
        records = manifest.read_bytes().split(b"\0")
        if records.pop() != b"":
            raise ValueError("Missing final NUL in manifest")
        files = []
        for i, record in enumerate(records):
            path = Path(os.fsdecode(record))
            if path.parent != root or not regular_pdf(path):
                raise ValueError(f"Invalid PDF in manifest at index {i}")
            files.append(path)
    if not files or len(set(files)) != len(files):
        raise ValueError("Expected a nonempty set of distinct PDF files")
    return files


def preview(path, *, timeout=12):
    # Freeze the benchmark contract independently of the installed client.
    return subprocess.check_output(
        ["pdftotext", "-f", "1", "-l", "3", "-nopgbrk", path, "-"],
        stderr=subprocess.DEVNULL,
        timeout=timeout,
    )[:36_000]


def text_reply(text):
    return b"PDF1 %d\n" % len(text) + text
