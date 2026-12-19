"""Internal syntax captures slice the original Markdown, not the AST."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch

from mal_markdown import JsonSerializer, MarkdownParser, MarkdownSpec, render_html
from mal_markdown.parser._syntax import Capture, SyntaxRecorder
from tests.conformance.test_gfm import CASES as GFM
from tests.conformance.test_stage2_blocks import CASES as COMMONMARK
from tests.integration.test_locations import walk


class SyntaxTrackingTests(TestCase):
    def captures(self, source, spec='commonmark'):
        parser = MarkdownParser(spec=spec, line_numbers=True)
        document, captures = parser._parse_with_syntax(source)
        ordinary = parser.parse(source)
        self.assertEqual(document, ordinary)
        self.assertEqual([(n.source, n.line) for n in walk(document)],
                         [(n.source, n.line) for n in walk(ordinary)])
        self.assertEqual(JsonSerializer().to_json(document), JsonSerializer().to_json(ordinary))
        options = dict(spec=spec, full_document=False, line_numbers=True)
        self.assertEqual(render_html(document, **options), render_html(ordinary, **options))
        return captures

    def test_normalized_boundaries(self):
        # Leading BOM, CRLF, CR, LF, NUL, CRLF. Only BOM and CRLF change length.
        positions = SyntaxRecorder('\ufeffa\r\nb\rc\nd\x00\r\n')
        self.assertEqual([positions.original(i) for i in range(10)],
                         [1, 2, 4, 5, 6, 7, 8, 9, 10, 12])
        self.assertEqual(self.captures('\ufeff\r\n'), ())

    def test_heading_before_section_grouping(self):
        source = '\ufeff# **猫🐈**  ## \r\n\r\nbody'
        self.assertEqual(self.captures(source), (
            Capture(1, 2, 'heading', 'marker'),
            Capture(3, 9, 'heading.1', 'content'),
            Capture(3, 5, 'strong', 'marker'),
            Capture(5, 7, 'strong', 'content'),
            Capture(7, 9, 'strong', 'marker'),
            Capture(11, 13, 'heading', 'marker'),
        ))

    def test_quote_prefix_and_crlf_split_content(self):
        source = '> *a\r\n> b*'
        self.assertEqual(self.captures(source), (
            Capture(0, 1, 'quote', 'marker'), Capture(2, 3, 'emphasis', 'marker'),
            Capture(3, 4, 'emphasis', 'content'), Capture(6, 7, 'quote', 'marker'),
            Capture(8, 9, 'emphasis', 'content'), Capture(9, 10, 'emphasis', 'marker'),
        ))

    def test_setext_after_reference_definition_and_lazy_continuation(self):
        source = '> [id]: /url\r\n> *同じ\r同じ*\n> ---'
        spans = self.captures(source)
        for kind, expected in [('heading.2', ['*同じ', '同じ*']), ('heading', ['---']),
                               ('emphasis', ['*', '同じ', '同じ', '*']),
                               ('quote', ['>', '>', '>'])]:
            self.assertEqual([source[c.start:c.end] for c in spans if c.kind == kind], expected)
        self.assertEqual(self.captures('---'), (Capture(0, 3, 'thematic_break', 'marker'),))

    def test_tab_list_task_and_definition_order(self):
        source = '>\t- [x] \r\n>   **同**\n\n[^f]: **同**\n\n**同**[^f]'
        spans = self.captures(source, 'gfm-on-github')
        self.assertEqual([c.start for c in spans if c.kind == 'strong' and c.role == 'content'],
                         [i for i, ch in enumerate(source) if ch == '同'])

    def test_nested_and_partially_consumed_runs(self):
        for source, expected in [
            ('***猫***', [(0, 1), (1, 3), (4, 6), (6, 7)]),
            ('**a***b*', [(0, 2), (3, 5), (5, 6), (7, 8)]),
            ('*a***b**', [(0, 1), (2, 3), (3, 5), (6, 8)]),
            ('[***a**](url)', [(0, 1), (2, 4), (5, 7), (7, 8), (8, 9), (12, 13)]),
        ]:
            with self.subTest(source=source):
                spans = self.captures(source)
                self.assertEqual([(c.start, c.end) for c in spans if c.role == 'marker'], expected)
        self.assertFalse(self.captures('**未完'))
        self.assertFalse(self.captures('~~x~~'))
        self.assertEqual(self.captures('~~x~~', 'gfm')[1],
                         Capture(2, 3, 'strikethrough', 'content'))

    def test_literal_and_decoded_text(self):
        source = '\\* &amp; ` **literal** ` *\x00e\u0301*'
        spans = self.captures(source)
        self.assertEqual([source[c.start:c.end] for c in spans],
                         ['\\*', '&amp;', '`', ' **literal** ', '`', '*', '\x00e\u0301', '*'])

    def test_table_surviving_cells_and_escaped_pipes(self):
        source = ('> before\r\n> | **a\\|b** | b |\r\n> |---|---|\r\n'
                  '> | x\\|y\\|**z** | `a\\|b` | **discard** |\r\n> | **last** |')
        spans = self.captures(source, 'gfm')
        self.assertEqual([source[c.start:c.end] for c in spans if c.kind == 'strong'
                          and c.role == 'content'], ['a\\|b', 'z', 'last'])
        self.assertEqual([source[c.start:c.end] for c in spans if c.kind == 'code.inline'],
                         ['a\\|b'])
        self.assertEqual([source[c.start:c.end] for c in spans if c.kind == 'escape'],
                         ['\\|'] * 4)
        self.assertTrue(all(source[c.start:c.end] == '|' for c in spans if c.kind == 'table.pipe'))

    def test_failed_table_and_formula_lookahead(self):
        source = 'a\\|b|c\n-|-|-'
        spans = self.captures(source, 'gfm')
        self.assertEqual(spans, (Capture(1, 3, 'escape', 'content'),))
        for end in ('', '\n> $$'):
            source = '> $$\n> **x**' + end
            spans = self.captures(source, 'gfm-on-github')
            self.assertEqual([c.start for c in spans if c.kind == 'quote'],
                             [i for i, ch in enumerate(source) if ch == '>'])
            self.assertEqual(any(c.kind == 'strong' for c in spans), not end)

    def test_recording_is_optional_and_document_local(self):
        parser = MarkdownParser()
        with patch('mal_markdown.parser.core.SyntaxRecorder', side_effect=AssertionError):
            parser.parse('# *text*')
        sources = ['**a**', '\ufeff# same', '> **x**', ''] * 5
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(parser._parse_with_syntax, sources))
        self.assertEqual(results, [parser._parse_with_syntax(s) for s in sources])

    def test_conformance_inputs(self):
        for spec in MarkdownSpec:
            parser = MarkdownParser(spec=spec, line_numbers=True)
            for case in COMMONMARK if spec == MarkdownSpec.COMMONMARK else GFM:
                with self.subTest(spec=spec, example=case['example']):
                    text = case['markdown']
                    doc, spans = parser._parse_with_syntax(text)
                    ordinary = parser.parse(text)
                    self.assertEqual(doc, ordinary)
                    self.assertEqual([(n.source, n.line) for n in walk(doc)],
                                     [(n.source, n.line) for n in walk(ordinary)])
                    self.assertEqual([s.start for s in spans], sorted(s.start for s in spans))
                    for span in spans:
                        self.assertTrue(0 <= span.start < span.end <= len(text))
                        self.assertNotRegex(text[span.start:span.end], r'[\r\n]')
