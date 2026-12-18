"""Regression tests for API introspection and exceptional resource cleanup."""
import errno
import os
import tempfile
import unittest
from importlib.resources import files
from pathlib import Path
from typing import get_type_hints
from unittest.mock import patch

from mal_markdown import parse
from mal_markdown.cli.io import _write_file
from mal_markdown.parser.source import LineScanner, SourceLine


class TypeContractTests(unittest.TestCase):
    def test_recursive_public_return_annotation(self) -> None:
        hints = get_type_hints(parse)
        self.assertIs(hints['source'], str)
        self.assertIs(hints['return'].__origin__, dict)
        self.assertEqual(parse(''), {'type': 'root', 'contents': []})

    def test_typed_package_marker(self) -> None:
        self.assertTrue(files('mal_markdown').joinpath('py.typed').is_file())


class ResourceTests(unittest.TestCase):
    def test_fdopen_failure_closes_descriptor(self) -> None:
        captured: list[int] = []

        def fail(fd: int, *args: object, **kwargs: object) -> None:
            captured.append(fd)
            self.assertIs(kwargs.get('closefd'), False)
            raise OSError(errno.EMFILE, 'injected fdopen failure')

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'output.json'
            path.write_bytes(b'old')
            try:
                with patch('mal_markdown.cli.io.os.fdopen', side_effect=fail):
                    with self.assertRaises(OSError) as caught:
                        _write_file(path, b'new')
                self.assertEqual(caught.exception.errno, errno.EMFILE)
                self.assertEqual(len(captured), 1)
                with self.assertRaises(OSError) as closed:
                    os.fstat(captured[0])
                self.assertEqual(closed.exception.errno, errno.EBADF)
                self.assertEqual(path.read_bytes(), b'old')
                self.assertEqual(list(Path(tmp).iterdir()), [path])
            finally:
                # Clean up even if a future regression leaks the descriptor.
                for fd in captured:
                    try:
                        os.fstat(fd)
                    except OSError:
                        pass
                    else:
                        os.close(fd)

    def test_resolve_runtime_error_is_io_error(self) -> None:
        with patch.object(Path, 'resolve', side_effect=RuntimeError('loop')):
            with self.assertRaises(OSError) as caught:
                _write_file(Path('output.json'), b'new')
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)

    @unittest.skipUnless(os.name == 'posix', 'POSIX device test')
    def test_special_file_is_not_replaced(self) -> None:
        path = Path(os.devnull)
        before = path.stat()
        _write_file(path, b'{}\n')
        after = path.stat()
        self.assertEqual((before.st_dev, before.st_ino, before.st_mode),
                         (after.st_dev, after.st_ino, after.st_mode))


class LineViewTests(unittest.TestCase):
    def test_view_value_contract(self) -> None:
        original = SourceLine('\tword', 0, 5, 1, False)
        view = LineScanner(original).after_columns(2)
        equivalent = SourceLine('  word', 0, 5, 1, False, 2)
        self.assertEqual(view, equivalent)
        self.assertEqual(hash(view), hash(equivalent))
        self.assertEqual(repr(view), repr(equivalent))
        self.assertNotEqual(view, original)
        self.assertNotEqual(view, '  word')

    def test_negative_indent_is_rejected(self) -> None:
        scanner = LineScanner(SourceLine('  x', 0, 3, 1, False))
        with self.assertRaises(ValueError):
            scanner.after_columns(-1)
