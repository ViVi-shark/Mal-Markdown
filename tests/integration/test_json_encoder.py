"""Regressions for JSON encoding without recursion-limit changes."""
import hashlib
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from mal_markdown import JsonSerializer, parse, parse_json
from mal_markdown.nodes import BlockQuote, Document, Paragraph, Text
from tests.json_reference import digest, fragments


class JsonEncoderTests(unittest.TestCase):
    def test_deep_markdown_compact(self):
        limit = sys.getrecursionlimit()
        for source in ('> ' * 5000 + 'x', '- ' * 3000 + 'x',
                       '> - ' * 2000 + 'x', '*' * 10000 + 'x' + '*' * 10000,
                       '![' * 5000 + 'x' + '](/u)' * 5000):
            with self.subTest(prefix=source[:8]):
                self.assertEqual(parse_json(source), ''.join(fragments(parse(source))))
        self.assertEqual(sys.getrecursionlimit(), limit)

    def test_deep_manual_ast_pretty(self):
        node = Paragraph((Text('日本語😀\x00\r\n\ufeff'),))
        for _ in range(1000):
            node = BlockQuote((node,))
        document = Document((node,))
        serializer = JsonSerializer()
        expected = serializer.to_dict(document)
        for indent in (None, 0, 2, 4):
            with self.subTest(indent=indent):
                encoded = serializer.to_json(document, indent=indent)
                self.assertEqual(hashlib.sha256(encoded.encode('utf-8')).hexdigest(),
                                 digest(expected, indent))

    def test_cli_deep_output(self):
        source = '> ' * 1000 + 'x'
        for pretty in (False, True):
            with self.subTest(pretty=pretty):
                cmd = [sys.executable, '-m', 'mal_markdown', 'parse']
                if pretty:
                    cmd.append('--pretty')
                process = subprocess.run(cmd, input=source.encode(), capture_output=True,
                                         timeout=30)
                self.assertEqual(process.returncode, 0, process.stderr)
                self.assertEqual(process.stderr, b'')
                expected = ''.join(fragments(parse(source), 2 if pretty else None)) + '\n'
                self.assertEqual(process.stdout, expected.encode('utf-8'))

    def test_encoder_dependency_not_standard_fallback(self):
        with patch('json.dumps', side_effect=AssertionError('stdlib encoder called')):
            self.assertEqual(parse_json('x'),
                             '{"type":"root","contents":[{"type":"paragraph","contents":'
                             '[{"type":"text","text":"x"}]}]}')

    def test_reference_format_matches_stdlib(self):
        value = parse('# 日本語\n\n- [x](/u "title")\n- **雪**')
        for indent in (None, 0, 2, 4):
            self.assertEqual(''.join(fragments(value, indent)), json.dumps(
                value, ensure_ascii=False, indent=indent,
                separators=(',', ':') if indent is None else None))
