"""CLI I/O and process contracts; reuse official Markdown inputs."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mal_markdown import parse, parse_json
from tests.conformance.test_stage2_blocks import CASES

SOURCE = next(c['markdown'] for c in CASES if c['example'] == 32)


def invoke_raw(*args, data=None):
    # Absolutize relative PYTHONPATH so subprocess tests also work from any cwd.
    env = os.environ.copy()
    env['PYTHONPATH'] = os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p)
    env['PYTHONIOENCODING'] = 'ascii'  # JSON I/O must still be UTF-8.
    return subprocess.run([sys.executable, '-m', 'mal_markdown', *map(str, args)],
                          input=data, capture_output=True, env=env, timeout=15)


def invoke(*args, data=None):
    return invoke_raw('parse', *args, data=data)


class CliTests(unittest.TestCase):
    def test_default_stdin_stdout(self):
        result = invoke(data=SOURCE.encode('utf-8'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b'')
        self.assertEqual(result.stdout, (parse_json(SOURCE) + '\n').encode('utf-8'))

    def test_explicit_dash_and_pretty(self):
        result = invoke('-', '--output', '-', '--pretty', data=SOURCE.encode('utf-8'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, (parse_json(SOURCE, indent=2) + '\n').encode('utf-8'))
        self.assertEqual(result.stderr, b'')

    def test_file_input_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / '入力.md'
            output = Path(tmp) / '結果.json'
            source.write_bytes(b'\xef\xbb\xbf' + SOURCE.replace('\n', '\r\n').encode('utf-8'))
            result = invoke(source)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), parse(SOURCE))
            result = invoke(source, '-o', output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, b'')
            self.assertEqual(result.stderr, b'')
            self.assertEqual(output.read_bytes(), (parse_json(SOURCE) + '\n').encode('utf-8'))

    def test_stdin_to_file_and_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'output.json'
            output.write_bytes(b'old data')
            result = invoke('-o', output, data=SOURCE.encode('utf-8'))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, b'')
            self.assertEqual(json.loads(output.read_bytes()), parse(SOURCE))

    def test_help(self):
        result = invoke('--help')
        self.assertEqual(result.returncode, 0)
        self.assertIn(b'--pretty', result.stdout)
        self.assertEqual(result.stderr, b'')

    def test_root_help_lists_commands_not_parse_options(self):
        result = invoke_raw('--help')
        self.assertEqual(result.returncode, 0)
        self.assertIn(b'parse', result.stdout)
        self.assertNotIn(b'--pretty', result.stdout)
        self.assertEqual(result.stderr, b'')

    def test_command_is_required(self):
        for args in ((), ('document.md',), ('--pretty',), ('render',)):
            with self.subTest(args=args):
                result = invoke_raw(*args, data=b'# x')
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b'')
                self.assertIn(b'error:', result.stderr)

    def test_invalid_arguments(self):
        for args in (('--unknown',), ('-o',), ('a', 'b')):
            with self.subTest(args=args):
                result = invoke(*args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b'')
                self.assertIn(b'error:', result.stderr)

    def test_missing_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = invoke(Path(tmp) / 'missing.md')
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b'')
            self.assertIn(b'mal-markdown:', result.stderr)
            self.assertNotIn(b'Traceback', result.stderr)

    def test_invalid_utf8_does_not_truncate_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'output.json'
            output.write_bytes(b'keep')
            result = invoke('-o', output, data=b'\xff')
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b'')
            self.assertIn(b'mal-markdown:', result.stderr)
            self.assertEqual(output.read_bytes(), b'keep')

    def test_output_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = invoke('-o', Path(tmp) / 'missing' / 'output.json', data=b'')
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b'')
            self.assertIn(b'mal-markdown:', result.stderr)

    @unittest.skipUnless(os.name == 'posix', 'closed-pipe descriptor test requires POSIX')
    def test_closed_stdout_pipe(self):
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        env = os.environ.copy()
        env['PYTHONPATH'] = os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p)
        try:
            result = subprocess.run([sys.executable, '-m', 'mal_markdown', 'parse'],
                                    input=SOURCE.encode('utf-8'), stdout=write_fd,
                                    stderr=subprocess.PIPE, env=env, timeout=15)
        finally:
            os.close(write_fd)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b'mal-markdown:', result.stderr)
        self.assertNotIn(b'Exception ignored', result.stderr)
