# SPDX-License-Identifier: GPL-2.0-or-later
"""PDF text previews for Linux with optional parallel batches."""

from importlib.metadata import version

from ._reader import (
    MAX_BYTES,
    MAX_PAGES,
    BatchResult,
    PDFError,
    Preview,
    Reader,
    ReaderError,
    native_path,
    read,
    read_batch,
    read_many,
)

__version__ = version("inkskim")
__all__ = [
    "MAX_BYTES",
    "MAX_PAGES",
    "BatchResult",
    "PDFError",
    "Preview",
    "Reader",
    "ReaderError",
    "__version__",
    "native_path",
    "read",
    "read_batch",
    "read_many",
]
