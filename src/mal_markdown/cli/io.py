"""Shared CLI UTF-8 input and failure-safe byte output."""
import os
import stat
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO


def _read_source(path: str) -> str:
    data = sys.stdin.buffer.read() if path == '-' else Path(path).read_bytes()
    return data.decode('utf-8')


class _Utf8Writer:
    """Encode individual output fragments without closing the binary sink."""

    def __init__(self, stream: BinaryIO) -> None:
        self._stream = stream

    def write(self, text: str, /) -> int:
        data = text.encode('utf-8')
        if self._stream.write(data) != len(data):
            raise OSError('incomplete UTF-8 output write')
        return len(text)


@contextmanager
def _open_output(path: str) -> Iterator[BinaryIO]:
    if path == '-':
        yield sys.stdout.buffer
        sys.stdout.buffer.flush()
    else:
        with _open_file(Path(path)) as stream:
            yield stream


def _write_file(path: Path, data: bytes) -> None:
    """Write bytes through the same atomic output transaction."""
    with _open_file(path) as stream:
        if stream.write(data) != len(data):
            raise OSError('incomplete output write')


@contextmanager
def _open_file(path: Path) -> Iterator[BinaryIO]:
    # Preserve the prior follow-symlinks behavior, including dangling links.
    try:
        target = path.resolve()
    except RuntimeError as exc:
        raise OSError(str(exc)) from exc
    try:
        mode = target.stat().st_mode
    except FileNotFoundError:
        mode = None
    if mode is not None and not stat.S_ISREG(mode):
        # Devices/FIFOs/directories are not replaceable regular output files.
        with target.open('wb') as stream:
            yield stream
        return
    if mode is not None:
        # Check the existing file's write access without truncating it.
        os.close(os.open(target, os.O_WRONLY))
    fd, name = tempfile.mkstemp(prefix='.mal-markdown-', suffix='.tmp', dir=target.parent)
    temporary = Path(name)
    try:
        # Retain sole ownership of fd, even if fdopen itself fails.
        # Close before replacement (required on platforms such as Windows).
        try:
            with os.fdopen(fd, 'wb', closefd=False) as stream:
                yield stream
                stream.flush()
                if mode is not None:
                    os.chmod(temporary, stat.S_IMODE(mode) & 0o777)
                os.fsync(stream.fileno())
        finally:
            os.close(fd)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
