# SPDX-License-Identifier: GPL-2.0-or-later
"""A synchronous client for the PDF1 preview protocol."""

from __future__ import annotations

import os
import select
import signal
import stat
import subprocess
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from math import ceil, isfinite
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING, Literal, TypeVar

if TYPE_CHECKING:
    from concurrent.futures import Future, ThreadPoolExecutor

_WINDOWS = os.name == "nt"
_CREATE_FLAGS = subprocess.CREATE_NO_WINDOW if _WINDOWS else 0

PathLike = str | os.PathLike[str]
_T = TypeVar("_T")
MAX_BYTES = 36_000
MAX_PAGES = 3
DEFAULT_TIMEOUT = 12.0
DEFAULT_WORKERS = 1
# Room for a PDF1 status line including its trailing newline.
_MAX_HEADER_BYTES = 17
# Give a failed worker one fresh start on the next file.
_MAX_CONSECUTIVE_FAILURES = 2


class PDFError(Exception):
    """The selected reader could not extract a preview."""


class ReaderError(PDFError):
    """The native process failed to start or broke its protocol."""


@dataclass(frozen=True, slots=True)
class Preview:
    """Raw, bounded output. An empty result alone does not imply drawings."""

    data: bytes
    drawings_only: bool
    backend: Literal["inkskim", "pdftotext"]
    has_warnings: bool = False

    @property
    def text(self) -> str:
        """Decode UTF-8, replacing invalid or incomplete characters."""
        return self.data.decode("utf-8", errors="replace")


@dataclass(frozen=True, slots=True)
class BatchResult:
    """One input in order, with either a preview or an error message."""

    path: PathLike
    preview: Preview | None
    error: str | None


def _check_paths(paths: Iterable[PathLike]) -> None:
    if isinstance(paths, (str, bytes, os.PathLike)):
        raise TypeError("Pass an iterable of paths, or use read() for one path")


def native_path() -> Path:
    """Return the installed batch executable, for clients using raw PDF1."""
    name = "pdftotext-batch.exe" if _WINDOWS else "pdftotext-batch"
    return Path(__file__).with_name("bin") / name


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError("PDF preview exceeded the time limit")
    return remaining


def _read_chunk(fd: int, poller: select.poll | None, deadline: float) -> bytes:
    while poller is not None and not poller.poll(ceil(min(_remaining(deadline), 60) * 1000)):
        # The poll timeout is capped, so long deadlines may require another poll.
        continue
    block = os.read(fd, MAX_BYTES + _MAX_HEADER_BYTES)
    if not block:
        raise ReaderError("The native reader closed the pipe during a preview")
    return block


def _response(fd: int, deadline: float) -> Preview | None:
    """Read one bounded reply. There is exactly one request in flight."""
    poller = None
    if not _WINDOWS:
        poller = select.poll()
        poller.register(fd, select.POLLIN)
    data = bytearray()
    # The first read can include part or all of the text, even for large previews.
    while b"\n" not in data and len(data) < _MAX_HEADER_BYTES:
        data.extend(_read_chunk(fd, poller, deadline))
    end = data.find(b"\n")
    if not 0 <= end < _MAX_HEADER_BYTES or not data.startswith(b"PDF1 "):
        raise ReaderError("Malformed PDF1 response")
    status = data[5:end]
    del data[: end + 1]
    if status == b"error" and not data:
        return None
    warned = status.startswith(b"warn ")
    if warned:
        status = status[5:]
    if status == b"paths" and not data:
        return Preview(b"", True, "inkskim", warned)
    if not status.isdigit():
        raise ReaderError("Invalid PDF1 byte count")
    size = int(status)
    if size > MAX_BYTES:
        raise ReaderError("PDF1 byte count exceeds the preview limit")

    while len(data) < size:
        data.extend(_read_chunk(fd, poller, deadline))
    if len(data) > size:
        raise ReaderError("Too many bytes in the PDF1 response")
    return Preview(bytes(data), False, "inkskim", warned)


def _exchange(proc: subprocess.Popen[bytes], path: Path, deadline: float) -> Preview | None:
    if proc.stdin is None or proc.stdout is None:
        raise ReaderError("The native reader is missing a pipe")
    request = (str(path).encode("utf-8") if _WINDOWS else os.fsencode(path)) + b"\0"
    if proc.stdin.write(request) != len(request):
        raise ReaderError("Short write to the native reader")
    return _response(proc.stdout.fileno(), deadline)


def _fallback(path: Path, deadline: float) -> Preview:
    command = ["pdftotext", "-f", "1", "-l", str(MAX_PAGES), "-nopgbrk", "-eol", "unix", str(path), "-"]
    # TimeoutError is also an OSError. Keep an exhausted budget distinct from a launch failure.
    remaining = _remaining(deadline)
    try:
        result = subprocess.run(
            command, capture_output=True, timeout=remaining, check=False, creationflags=_CREATE_FLAGS
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("pdftotext exceeded the time limit") from exc
    except OSError as exc:
        raise ReaderError("Cannot start the pdftotext fallback") from exc
    if result.returncode:
        reason = result.stderr[:512].decode("utf-8", errors="replace").strip()
        raise PDFError(reason or f"pdftotext exited with status {result.returncode}")
    return Preview(result.stdout[:MAX_BYTES], False, "pdftotext", bool(result.stderr))


def _finish_input(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is not None and proc.stdin is not None and not proc.stdin.closed:
        proc.stdin.close()


class _ReaderPool:
    """A native process and its recovery state belong to one pool thread."""

    def __init__(self, owner: Reader, workers: int):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Lock, local

        self._owner = owner
        self._workers = workers
        self._local = local()
        self._readers: list[Reader] = []
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="inkskim")

    def _run(self, operation: Callable[[Reader, PathLike], _T], path: PathLike) -> _T:
        reader = getattr(self._local, "reader", None)
        if reader is None:
            self._local.reader = reader = Reader()
            with self._lock:
                self._readers.append(reader)
        # Settings can change between batches. Recovery state stays local to the worker.
        reader.timeout = self._owner.timeout
        reader.fallback = self._owner.fallback
        return operation(reader, path)

    def submit(self, operation: Callable[[Reader, PathLike], _T], path: PathLike) -> Future[_T]:
        try:
            return self._executor.submit(self._run, operation, path)
        except RuntimeError as exc:
            raise ReaderError("Could not start a PDF worker. Try fewer workers.") from exc

    def ordered(
        self, operation: Callable[[Reader, PathLike], _T], paths: Iterable[PathLike]
    ) -> Iterator[_T]:
        # Keep work available behind a slow PDF without exhausting a streaming input.
        pending: deque[Future[_T]] = deque()
        window = self._workers * (8 if isinstance(paths, (list, tuple)) else 2)
        source = iter(paths)
        input_error = None
        try:
            while True:
                try:
                    path = next(source)
                except StopIteration:
                    break
                except Exception as exc:
                    # Report discovery failures after the paths that came before them.
                    input_error = exc
                    break
                pending.append(self.submit(operation, path))
                if len(pending) == window:
                    yield pending.popleft().result()
            while pending:
                yield pending.popleft().result()
            if input_error is not None:
                raise input_error
        finally:
            for future in pending:
                future.cancel()

    def close(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=True)
        # Signal EOF to every idle process first so they can exit concurrently.
        for reader in self._readers:
            _finish_input(reader._process)
        for reader in self._readers:
            reader.close()
        self._readers.clear()


class Reader:
    """Reuse native workers across calls. Only batch operations run files in parallel."""

    def __init__(
        self, *, timeout: float = DEFAULT_TIMEOUT, fallback: bool = True, workers: int = DEFAULT_WORKERS
    ):
        if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
            raise ValueError("workers must be a positive integer")
        if not isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive, finite number of seconds")
        self.timeout = timeout
        self.fallback = fallback
        self._pool = _ReaderPool(self, workers) if workers > 1 else None
        self._process: subprocess.Popen[bytes] | None = None
        self._pipe_io: ThreadPoolExecutor | None = None
        self._failures = 0
        self._disable_mmap = False
        self._closed = False

    def __enter__(self) -> Reader:
        if self._closed:
            raise ValueError("Reader is closed")
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.close()

    def _stop(self, *, abort: bool = False) -> None:
        proc, self._process = self._process, None
        if proc is None:
            return
        with proc:
            if abort:
                proc.kill()
            # Killing the child first releases a blocked Windows pipe operation.
            if self._pipe_io is not None:
                self._pipe_io.shutdown(wait=True, cancel_futures=True)
                self._pipe_io = None
            _finish_input(proc)
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if not _WINDOWS and proc.returncode == -signal.SIGBUS:
            # A mapped input may have shrunk. Change only this reader's next workers.
            self._disable_mmap = True

    def close(self) -> None:
        """Finish the batch and reap the worker. Safe to call more than once."""
        self._closed = True
        if self._pool is not None:
            self._pool.close()
            self._pool = None
        self._stop()

    def _request(self, path: Path, deadline: float) -> Preview | None:
        if self._process is None:
            self._process = subprocess.Popen(
                [native_path(), "--diagnostics"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
                creationflags=_CREATE_FLAGS,
                env={**os.environ, "INKSKIM_DISABLE_MMAP": "1"} if self._disable_mmap else None,
            )
        if not _WINDOWS:
            return _exchange(self._process, path, deadline)

        # Windows cannot poll anonymous pipes. Reuse one blocking I/O thread
        # per child, keeping the calling thread free to enforce the deadline.
        from concurrent.futures import ThreadPoolExecutor
        from concurrent.futures import TimeoutError as FutureTimeout

        if self._pipe_io is None:
            self._pipe_io = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inkskim-pipe")
        reply = self._pipe_io.submit(_exchange, self._process, path, deadline)
        try:
            return reply.result(timeout=_remaining(deadline))
        except FutureTimeout as exc:
            raise TimeoutError("PDF preview exceeded the time limit") from exc

    def extract(self, path: PathLike) -> Preview:
        """Read a regular file and retain the backend, raw bytes and drawing status."""
        if self._closed:
            raise ValueError("Reader is closed")
        if self._pool is not None:
            return self._pool.submit(Reader.extract, path).result()
        source = Path(path).absolute()
        mode = source.stat().st_mode
        if stat.S_ISDIR(mode):
            raise IsADirectoryError(str(source))
        if not stat.S_ISREG(mode):
            raise ValueError("InkSkim expects a regular file")
        deadline = monotonic() + self.timeout
        if self.fallback and self._failures >= _MAX_CONSECUTIVE_FAILURES:
            return _fallback(source, deadline)
        try:
            result = self._request(source, deadline)
        except TimeoutError:
            self._stop(abort=True)
            raise
        except (ReaderError, OSError) as exc:
            self._stop(abort=True)
            if not self.fallback:
                raise ReaderError(f"Native reader failed for {source}") from exc
            self._failures += 1
        except BaseException:
            self._stop(abort=True)
            raise
        else:
            # A valid rejection still means the worker is healthy.
            self._failures = 0
            if result is not None:
                return result
            if not self.fallback:
                raise PDFError(f"Could not preview {source} with the native reader")
        return _fallback(source, deadline)

    def _map(
        self, operation: Callable[[Reader, PathLike], _T], paths: Iterable[PathLike]
    ) -> Iterator[_T]:
        if self._closed:
            raise ValueError("Reader is closed")
        _check_paths(paths)
        if self._pool is not None:
            yield from self._pool.ordered(operation, paths)
        else:
            for path in paths:
                yield operation(self, path)

    def _batch_item(self, path: PathLike) -> BatchResult:
        try:
            return BatchResult(path, self.extract(path), None)
        except (PDFError, OSError, ValueError) as exc:
            # Retaining exceptions would also retain tracebacks and previous requests.
            return BatchResult(path, None, str(exc) or type(exc).__name__)

    def extract_many(self, paths: Iterable[PathLike]) -> Iterator[BatchResult]:
        """Yield outcomes in input order. Errors from the input iterator still propagate."""
        yield from self._map(Reader._batch_item, paths)

    def read(self, path: PathLike) -> str:
        """Get just the preview text of one document."""
        return self.extract(path).text


def read(path: PathLike, *, timeout: float = DEFAULT_TIMEOUT, fallback: bool = True) -> str:
    """Read up to the first three pages and 36,000 UTF-8 bytes of a PDF."""
    with Reader(timeout=timeout, fallback=fallback) as reader:
        return reader.read(path)


def read_many(
    paths: Iterable[PathLike],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    fallback: bool = True,
    workers: int = DEFAULT_WORKERS,
) -> list[str]:
    """Read in input order and raise the first error. The timeout applies per file."""
    with Reader(timeout=timeout, fallback=fallback, workers=workers) as reader:
        return list(reader._map(Reader.read, paths))


def read_batch(
    paths: Iterable[PathLike],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    fallback: bool = True,
    workers: int = DEFAULT_WORKERS,
) -> list[BatchResult]:
    """Collect ordered outcomes. Each worker processes one PDF at a time."""
    with Reader(timeout=timeout, fallback=fallback, workers=workers) as reader:
        return list(reader.extract_many(paths))
