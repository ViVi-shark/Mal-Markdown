"""Public syntax ranges, spec boundaries, UTF offsets and JSON contracts."""
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from mal_markdown import (
    Analysis, BlockParser, HighlightSpan, JsonSerializer, MarkdownSpec, analyze,
    convert_offsets, highlight, highlight_json, parse_ast, render_html,
)
from tests.conformance.test_gfm import CASES as GFM
from tests.conformance.test_stage2_blocks import CASES as COMMONMARK
from tests.integration.test_cli import invoke_raw

GITHUB = 'gfm-on-github'
SOURCE = '# **猫🐈**'
SPANS = (
    HighlightSpan(0, 1, ('punctuation.heading',)),
    HighlightSpan(2, 4, ('markup.heading.1', 'punctuation.strong')),
    HighlightSpan(4, 6, ('markup.heading.1', 'markup.strong')),
    HighlightSpan(6, 8, ('markup.heading.1', 'punctuation.strong')),
)


def pieces(source, tag, spec='commonmark'):
    return [source[s.start:s.end] for s in highlight(source, spec=spec) if tag in s.tags]


class HighlightTests(TestCase):
    def test_api(self):
        spans = highlight(SOURCE)
        self.assertEqual(spans, SPANS)
        self.assertIsInstance(spans, tuple)
        with self.assertRaises(FrozenInstanceError):
            spans[0].start = 1
        self.assertEqual(highlight('ordinary text\n\n**未完'), ())
        self.assertEqual(highlight(''), ())
        with self.assertRaises(ValueError):
            highlight('a', spec='unknown')
        with self.assertRaises(TypeError):
            analyze('', line_numbers=1)
        with self.assertRaises(TypeError):
            highlight(None)
        with self.assertRaises(ValueError):
            highlight('\ud800')
        for args in [(0, 0, ('tag',)), (-1, 2, ('tag',)), (0, 1, ()), (0, 1, ('a', 'a'))]:
            with self.assertRaises(ValueError):
                HighlightSpan(*args)

    def test_analyze_once(self):
        text = SOURCE + '\r\n\r\n~~a~~[^f]\n\n[^f]: $x$'
        expected = parse_ast(text, spec=GITHUB, line_numbers=True)
        with patch.object(BlockParser, 'parse', autospec=True, side_effect=BlockParser.parse) as p:
            result = analyze(text, spec=GITHUB, line_numbers=True)
            self.assertEqual(p.call_count, 1)
        self.assertIsInstance(result, Analysis)
        self.assertEqual(result.highlights, highlight(text, spec=GITHUB))
        self.assertEqual(result.document, expected)
        self.assertEqual(result.document.footnotes[0].line, 5)
        serializer = JsonSerializer()
        self.assertEqual(serializer.to_dict(result.document), serializer.to_dict(expected))
        opts = dict(full_document=False, spec=GITHUB, line_numbers=True)
        self.assertEqual(render_html(result.document, **opts), render_html(expected, **opts))

    def test_unicode_conversions(self):
        for unit, bounds in [('utf-16', (7, 9)), ('utf-8', (11, 13))]:
            end = convert_offsets(SOURCE, SPANS, unit=unit)[-1]
            self.assertEqual((end.start, end.end), bounds)
        source = '\ufeff🐈\r\n> *e\u0301\r\n> 猫*\r'
        spans = highlight(source)
        for unit, encoding, width in [('utf-16', 'utf-16-le', 2), ('utf-8', 'utf-8', 1)]:
            encoded = source.encode(encoding)
            converted = convert_offsets(source, iter(spans), unit=unit)
            for span, original in zip(converted, spans, strict=True):
                self.assertEqual(span.tags, original.tags)
                raw = encoded[width * span.start:width * span.end]
                self.assertEqual(raw.decode(encoding), source[original.start:original.end])
        with self.assertRaises(ValueError):
            convert_offsets('', SPANS, unit='utf-8')
        with self.assertRaises(ValueError):
            convert_offsets(SOURCE, reversed(SPANS), unit='utf-16')
        with self.assertRaises(ValueError):
            convert_offsets(SOURCE, SPANS, unit='other')

    def test_nesting_and_projection(self):
        source = '> **a *b\r\n> c\n> d* e**'
        middle = next(s for s in highlight(source) if source[s.start:s.end] == 'c')
        self.assertEqual(middle.tags, ('markup.strong', 'markup.emphasis'))
        self.assertEqual(pieces(source, 'punctuation.quote'), ['>'] * 3)
        source = '*a **b _z_** c*'
        inner = next(s for s in highlight(source) if source[s.start:s.end] == 'z')
        self.assertEqual(inner.tags, ('markup.strong', 'markup.emphasis'))
        self.assertEqual(highlight('# &amp;')[1].tags, ('markup.heading.1', 'entity'))
        self.assertEqual(highlight('***猫***')[2].tags, ('markup.emphasis', 'markup.strong'))
        self.assertEqual(highlight('&amp;&amp;'), (HighlightSpan(0, 10, ('entity',)),))
        self.assertEqual(pieces('title\n---\n\n---', 'punctuation.thematic_break'), ['---'])
        self.assertEqual(pieces('title\n---', 'markup.heading.2'), ['title'])
        self.assertEqual(pieces('a\\\nb  \nc\nd', 'punctuation.hard_break'), ['\\', '  '])

    def test_links_and_images(self):
        text = '[a **b**](<a b> "title") ![alt](url) <a@example.org>'
        self.assertEqual(pieces(text, 'link.destination'), ['a b', 'url', 'a@example.org'])
        self.assertEqual(pieces(text, 'link.title'), ['title'])
        self.assertEqual(pieces(text, 'image.alt'), ['alt'])
        self.assertEqual(pieces(text, 'link.text'), ['a ', '**', 'b', '**'])
        self.assertEqual(pieces(text, 'punctuation.link')[1], '](<')
        self.assertFalse(highlight('[bad](<bad\nurl)'))
        text = '[label][id] and ![id][]'
        self.assertFalse(highlight(text))
        text += '\n\n> [id]:\r\n>   /url\r\n>   "line1\n> line2"'
        self.assertEqual(pieces(text, 'link.destination'), ['/url'])
        self.assertEqual(pieces(text, 'link.label'), ['id', 'id'])
        self.assertEqual(pieces(text, 'link.title'), ['line1', 'line2'])
        self.assertEqual(pieces(text, 'image.alt'), ['id'])

    def test_literals(self):
        source = '>   ~~~ js\r\n>   **no**\r\n>   ~~~~\n\n    <tag>'
        self.assertEqual(pieces(source, 'punctuation.code'), ['~~~', '~~~~'])
        self.assertEqual(pieces(source, 'code.block'), ['**no**', '<tag>'])
        self.assertEqual(pieces(source, 'code.info'), ['js'])
        self.assertEqual(pieces('~~~\n*a*\nlast', 'code.block'), ['*a*', 'last'])
        self.assertEqual(pieces('x <i>hi</i>\n\n<div>\n**no**', 'html'),
                         ['<i>', '</i>', '<div>', '**no**'])
        self.assertEqual(pieces('` **a** `', 'code.inline'), [' **a** '])

    def test_gfm(self):
        source = '001. [x] ~~done~~\n002. [ ] www.example.com'
        self.assertEqual(pieces(source, 'punctuation.list'), ['001.', '002.'])
        for tag, expected in [('task.checked', '[x]'), ('task.unchecked', '[ ]'),
                              ('markup.strikethrough', 'done'),
                              ('link.destination', 'www.example.com')]:
            self.assertEqual(pieces(source, tag), [])
            for spec in ['gfm', GITHUB]:
                self.assertEqual(pieces(source, tag, spec), [expected])
        table = '| **a** | b |\n|:---|---:|\n| x\\|**y** | z |'
        self.assertFalse(pieces(table, 'table.header'))
        self.assertEqual(pieces(table, 'table.header', 'gfm'), ['**', 'a', '**', 'b'])
        self.assertEqual(pieces(table, 'markup.strong', 'gfm'), ['a', 'y'])
        self.assertEqual(pieces(table, 'escape', 'gfm'), ['\\|'])
        self.assertIn('|:---|---:|', pieces(table, 'punctuation.table', 'gfm'))

    def test_footnote_resolution(self):
        text = '[^a　b]\n\n[^a　b]: /url'
        self.assertEqual(pieces(text, 'footnote.definition', GITHUB), ['a　b'])
        self.assertEqual(pieces(text, 'footnote.reference', GITHUB), ['a　b'])
        self.assertFalse(pieces(text, 'footnote.reference', 'gfm'))
        self.assertFalse(highlight('[^missing]', spec=GITHUB))
        text = text.replace('　', ' ')
        self.assertFalse(pieces(text, 'footnote.reference', GITHUB))
        self.assertEqual(pieces(text, 'link.text', GITHUB), ['^a b'])

    def test_github(self):
        source = '> [!TIP]\r\n> $x$ $`**y**`$ :smile: :nonexistent_emoji:\n\n$$a$$'
        for tag, expected in [('alert.marker', ['[!TIP]']), ('emoji', [':smile:']),
                              ('math.inline', ['x', '**y**']), ('math.block', ['a'])]:
            self.assertEqual(pieces(source, tag, GITHUB), expected)
            self.assertFalse(pieces(source, tag, 'gfm'))
        source = '> $$\n> x\r\n> y$$\n\n~~~math\n**z**\n~~~'
        self.assertEqual(pieces(source, 'math.block', GITHUB), ['x', 'y', '**z**'])
        self.assertEqual(pieces(source, 'code.block', 'gfm'), ['**z**'])
        self.assertFalse(pieces('> $$\n> a', 'punctuation.math', GITHUB))

    def test_conformance_span_contract(self):
        for spec in MarkdownSpec:
            for case in COMMONMARK if spec == MarkdownSpec.COMMONMARK else GFM:
                text = case['markdown']
                previous = None
                with self.subTest(spec=spec, example=case['example']):
                    for span in highlight(text, spec=spec):
                        self.assertLessEqual(span.end, len(text))
                        self.assertNotRegex(text[span.start:span.end], r'[\r\n]')
                        if previous is not None:
                            self.assertLessEqual(previous.end, span.start)
                            if previous.end == span.start:
                                self.assertNotEqual(previous.tags, span.tags)
                        previous = span

    def test_json(self):
        self.assertEqual(json.loads(highlight_json(SOURCE)), {
            'version': 1, 'spec': 'commonmark', 'offset_unit': 'codepoint',
            'spans': [{'start': s.start, 'end': s.end, 'tags': list(s.tags)} for s in SPANS],
        })
        self.assertEqual(json.loads(highlight_json('', spec='GFM on GitHub'))['spec'], GITHUB)
        self.assertEqual(json.loads(highlight_json('plain'))['spans'], [])
        self.assertFalse(highlight_json(SOURCE).endswith('\n'))
        with self.assertRaises(ValueError):
            highlight_json('', indent=-1)


class HighlightCliTests(TestCase):
    def test_stdin(self):
        text = '\ufeff> **猫\r\n> 🐈**'
        result = invoke_raw('highlight', data=text.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, (highlight_json(text) + '\n').encode())
        self.assertEqual(result.stderr, b'')

    def test_files(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / '入力.md'
            out = Path(tmp) / '出力.json'
            text = '\ufeff# 見出し\r\n\r\n:smile:'
            path.write_bytes(text.encode())
            result = invoke_raw('highlight', '--pretty', '--spec', GITHUB, path, '-o', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, b'')
            self.assertEqual(out.read_bytes(),
                             (highlight_json(text, spec=GITHUB, indent=2) + '\n').encode())
            path.write_bytes(b'\xff')
            saved = out.read_bytes()
            self.assertEqual(invoke_raw('highlight', path, '-o', out).returncode, 1)
            self.assertEqual(out.read_bytes(), saved)
        self.assertEqual(invoke_raw('highlight', '--spec', 'unknown').returncode, 2)
