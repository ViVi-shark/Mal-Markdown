"""Regressions for stress findings not covered by the official examples."""
import itertools
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mal_markdown import JsonSerializer, parse, parse_ast, parse_inlines, parse_json
from mal_markdown.cli.io import _write_file
from mal_markdown.parser.common.link_syntax import DestinationIndex, scan_destination
from mal_markdown.nodes import BlockQuote, Document, Paragraph, Text


class DeepTreeTests(unittest.TestCase):
    def check_tree(self, ast, data, depth):
        # Do not depend on recursively implemented equality or JSON encoding.
        node = ast
        obj = data
        actual = 0
        while getattr(node, 'contents', ()):
            children = node.contents
            self.assertEqual(len(children), 1)
            self.assertEqual(len(obj['contents']), 1)
            node = children[0]
            obj = obj['contents'][0]
            self.assertEqual(obj['type'], node.type)
            if node.type == 'list':
                self.assertEqual(obj['ordered'], node.ordered)
                self.assertEqual(obj['tight'], node.tight)
            if node.type == 'image':
                self.assertEqual(obj['destination'], '/u')
            actual += 1
        self.assertEqual(actual, depth)
        self.assertEqual(obj, {'type': 'text', 'text': 'x'})

    def test_deep_blocks_and_dictionary(self):
        limit = sys.getrecursionlimit()
        for marker, n, factor in (('> ', 5000, 1), ('- ', 1000, 2), ('> - ', 1000, 3)):
            with self.subTest(marker=marker):
                source = marker * n + 'x\n'
                self.check_tree(parse_ast(source), parse(source), n * factor + 2)
        self.assertEqual(sys.getrecursionlimit(), limit)

    def test_deep_inlines_and_dictionary(self):
        for source in ('*' * 10000 + 'x' + '*' * 10000,
                       '![' * 5000 + 'x' + '](/u)' * 5000):
            with self.subTest(prefix=source[:8]):
                self.check_tree(parse_ast(source), parse(source), 5002)

    def test_deep_synthetic_ast(self):
        node = Paragraph((Text('x'),))
        for _ in range(5000):
            node = BlockQuote((node,))
        ast = Document((node,))
        self.check_tree(ast, JsonSerializer().to_dict(ast), 5002)

    def test_json_encoder_preserves_format(self):
        # The same compact/pretty format as the independent standard encoder.
        source = '> ' * 100 + 'x'
        data = parse(source)
        for indent in (None, 0, 2):
            expected = json.dumps(data, ensure_ascii=False, indent=indent,
                                  separators=(',', ':') if indent is None else None)
            self.assertEqual(parse_json(source, indent=indent), expected)


class SearchTests(unittest.TestCase):
    def test_destination_index_matches_existing_lexeme(self):
        rng = random.Random(1702)
        inputs = [''.join(chars) for n in range(5)
                  for chars in itertools.product('()\\x ', repeat=n)]
        inputs += [''.join(rng.choices('()\\<>a\t\n\x7f!?日', k=60))
                   for _ in range(500)]
        for text in inputs:
            index = DestinationIndex(text)
            for i in range(len(text) + 1):
                if text[i:i+1] == '<':  # angle destinations use the existing scanner
                    continue
                reference = scan_destination(text, i)
                self.assertEqual(index.bare_end(i), reference[1] if reference else None,
                                 (text, i))

    def test_unclosed_links_and_valid_tail(self):
        source = 'p ' + '[x](' * 16000
        self.assertEqual(parse_inlines(source), (Text(source),))
        nodes = parse_inlines(source + ' [ok](/u)')
        self.assertEqual(nodes[0], Text(source + ' '))
        self.assertEqual(nodes[1].destination, '/u')

    def test_unclosed_html_families(self):
        for marker in ('<?', '<!--', '<![CDATA[', '<!A'):
            with self.subTest(marker=marker):
                source = 'p ' + marker * 100000
                self.assertEqual(parse_inlines(source), (Text(source),))
        nodes = parse_inlines('p <?x?> <!--y--> <![CDATA[z]]> <!A>')
        self.assertEqual([n.text for n in nodes if n.type == 'html_inline'],
                         ['<?x?>', '<!--y-->', '<![CDATA[z]]>', '<!A>'])


class AtomicOutputTests(unittest.TestCase):
    def test_failed_sync_preserves_old_file_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'output.json'
            path.write_bytes(b'keep')
            with patch('mal_markdown.cli.io.os.fsync', side_effect=OSError('injected')):
                with self.assertRaises(OSError):
                    _write_file(path, b'new')
            self.assertEqual(path.read_bytes(), b'keep')
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_failed_replace_preserves_old_file_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'output.json'
            path.write_bytes(b'keep')
            with patch('mal_markdown.cli.io.os.replace', side_effect=OSError('injected')):
                with self.assertRaises(OSError):
                    _write_file(path, b'new')
            self.assertEqual(path.read_bytes(), b'keep')
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    @unittest.skipUnless(os.name == 'posix', 'POSIX permission and symlink test')
    def test_existing_mode_and_symlink_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'target.json'
            target.write_bytes(b'keep')
            target.chmod(0o640)
            link = Path(tmp) / 'link.json'
            link.symlink_to(target.name)
            _write_file(link, b'new')
            self.assertTrue(link.is_symlink())
            self.assertEqual(target.read_bytes(), b'new')
            self.assertEqual(target.stat().st_mode & 0o777, 0o640)
            self.assertCountEqual(Path(tmp).iterdir(), [target, link])
