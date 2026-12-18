"""Streaming output, ownership, exact formatting and atomic failure contracts."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import get_type_hints
from unittest.mock import patch

from mal_markdown import JsonSerializer, dump_json, parse, parse_ast, parse_json
from mal_markdown.cli import main
from mal_markdown.nodes import BlockQuote, Document, Paragraph, Text
from tests.json_reference import digest


class DigestSink:
    def __init__(self):
        self.hash = hashlib.sha256()
        self.count = 0
        self.maximum = 0

    def write(self, text):
        data = text.encode('utf-8')
        self.hash.update(data)
        self.count += 1
        self.maximum = max(self.maximum, len(data))
        return len(text)


class StreamingTests(unittest.TestCase):
    def test_all_official_outputs_match(self):
        cases = json.loads(Path('tests/fixtures/commonmark/spec-0.31.2.json').read_text(
            encoding='utf-8'))
        for case in cases:
            source = case['markdown']
            document = parse_ast(source)
            value = parse(source)
            for indent in (None, 0, 2, 4):
                with self.subTest(example=case['example'], indent=indent):
                    expected = json.dumps(value, ensure_ascii=False, indent=indent,
                                          separators=(',', ':') if indent is None else None)
                    fp = io.StringIO()
                    self.assertIsNone(JsonSerializer().dump(document, fp, indent=indent))
                    self.assertEqual(fp.getvalue(), expected)
                    fp = io.StringIO()
                    self.assertIsNone(dump_json(source, fp, indent=indent))
                    self.assertEqual(fp.getvalue(), expected)
                    self.assertEqual(parse_json(source, indent=indent), expected)

    def test_deep_stream_does_not_aggregate_output(self):
        node = Paragraph((Text('日本語😀\x00\r\n\ufeff'),))
        for _ in range(1500):
            node = BlockQuote((node,))
        document = Document((node,))
        serializer = JsonSerializer()
        limit = sys.getrecursionlimit()
        for indent in (None, 2):
            sink = DigestSink()
            with patch('jsongreipr.dumps', side_effect=AssertionError('dumps used')):
                serializer.dump(document, sink, indent=indent)
            self.assertEqual(sink.hash.hexdigest(), digest(serializer.to_dict(document), indent))
            self.assertGreater(sink.count, 1500)
            self.assertLess(sink.maximum, 10000)
        self.assertEqual(sys.getrecursionlimit(), limit)

    def test_caller_retains_sink_ownership(self):
        class Sink(io.StringIO):
            def flush(self):
                raise AssertionError('caller owns flush')
        sink = Sink('prefix')
        sink.seek(0, io.SEEK_END)
        dump_json('日本語', sink)
        self.assertFalse(sink.closed)
        self.assertEqual(sink.getvalue(), 'prefix' + parse_json('日本語'))
        self.assertIs(get_type_hints(dump_json)['return'], type(None))

    def test_invalid_inputs_do_not_write(self):
        sink = io.StringIO()
        for indent, error in ((True, TypeError), (-1, ValueError), ('2', TypeError)):
            with self.assertRaises(error):
                dump_json('x', sink, indent=indent)
        with self.assertRaises(ValueError):
            dump_json('\ud800', sink)
        with self.assertRaises(TypeError):
            JsonSerializer().dump(object(), sink)
        with self.assertRaises(TypeError):
            dump_json('x', object())
        self.assertEqual(sink.getvalue(), '')

    def test_sink_failure_is_propagated_after_partial_output(self):
        class Sink(io.StringIO):
            def write(self, text):
                if self.tell():
                    raise OSError('injected write failure')
                return super().write(text)
        sink = Sink()
        with self.assertRaisesRegex(OSError, 'injected write failure'):
            dump_json('x', sink)
        self.assertEqual(sink.getvalue(), '{')
        self.assertFalse(sink.closed)
        self.assertEqual(parse_json('x'), '{"type":"root","contents":[{"type":"paragraph","contents":'
                         '[{"type":"text","text":"x"}]}]}')

    def test_cli_streams_without_dumps(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'output.json'
            source = '> ' * 1000 + '日本語'
            with patch('jsongreipr.dumps', side_effect=AssertionError('dumps used')), \
                 patch('mal_markdown.cli.parse._read_source', return_value=source):
                self.assertEqual(main(['parse', '--pretty', '-o', str(output)]), 0)
            self.assertEqual(output.read_bytes(), (parse_json(source, indent=2)+'\n').encode())

    def test_cli_partial_serialization_preserves_existing_file(self):
        def fail(value, fp, **kwargs):
            fp.write('{"type":"root","contents":[')
            raise OSError('injected serialization failure')
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'output.json'
            output.write_bytes(b'KEEP')
            stderr = io.StringIO()
            with patch('jsongreipr.dump', side_effect=fail), \
                 patch('mal_markdown.cli.parse._read_source', return_value='x'), \
                 redirect_stderr(stderr):
                self.assertEqual(main(['parse', '-o', str(output)]), 1)
            self.assertEqual(output.read_bytes(), b'KEEP')
            self.assertEqual(list(Path(tmp).iterdir()), [output])
            self.assertIn('injected serialization failure', stderr.getvalue())
