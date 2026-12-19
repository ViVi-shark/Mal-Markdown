"""Editor operations must match clipping a fresh full-document parse."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from mal_markdown import (
    HighlightSession, HighlightSpan, InlineParser, MarkdownParser, MarkdownSpec,
    analyze, highlight, highlight_json, parse_ast,
)
from tests.conformance.test_gfm import CASES as GFM
from tests.conformance.test_stage2_blocks import CASES as COMMONMARK
from tests.integration.test_cli import invoke_raw
from tests.integration.test_locations import walk

GITHUB = 'gfm-on-github'


def clip(spans, start, end):
    return tuple(HighlightSpan(max(start, s.start), min(end, s.end), s.tags)
                 for s in spans if start < end and s.end > start and s.start < end)


class RangeTests(TestCase):
    def test_all_boundaries(self):
        for text in ['\ufeff# **猫🐈**\r\n', '> *a\r\n> b*', '*a **b _c_** d*',
                     'a|b\n-|-\nx\\|**y**|z', '[a][x]\n\n[x]: /u', '~~~\nx\n~~~']:
            full = highlight(text, spec=GITHUB)
            for a in range(len(text) + 1):
                for b in range(a, len(text) + 1):
                    with self.subTest(text=text, start=a, end=b):
                        self.assertEqual(highlight(text, spec=GITHUB, start=a, end=b),
                                         clip(full, a, b))

    def test_analyze_keeps_whole_document(self):
        text = '# title\r\n\r\n> first\r\n> **two**\r\n\r\n[^n]: note\r\n\r\nend[^n]'
        full = analyze(text, spec=GITHUB, line_numbers=True)
        for start, end in [(3, 3), (23, 27), (0, 3), (36, len(text))]:
            result = analyze(text, spec=GITHUB, start=start, end=end, line_numbers=True)
            self.assertEqual(result.document, full.document)
            self.assertEqual([(n.line, n.source) for n in walk(result.document)],
                             [(n.line, n.source) for n in walk(full.document)])
            self.assertEqual(result.highlights, clip(full.highlights, start, end))
        self.assertEqual(analyze(text, end=0).document, parse_ast(text))

    def test_window_skips_unrelated_inline_work(self):
        text = 'before\n\n> *a\n> b*\n\na|b\n-|-\ncat|dog\n\nend'
        index = text.index('b*')
        with patch.object(InlineParser, '_parse_fragment', autospec=True,
                          side_effect=InlineParser._parse_fragment) as parse:
            spans = highlight(text, start=index, end=index + 1, spec=GITHUB)
            self.assertEqual(spans, (HighlightSpan(index, index + 1, ('markup.emphasis',)),))
            self.assertEqual([c.args[1] for c in parse.call_args_list], ['*a\nb*'])
        with patch.object(MarkdownParser, '_document', side_effect=AssertionError):
            self.assertTrue(highlight(text, spec=GITHUB))

    def test_limits_and_defaults(self):
        for fn in (highlight, highlight_json, analyze, HighlightSession().highlight):
            for a, b in [(-1, None), (3, 2), (0, 4), (4, None)]:
                with self.assertRaises(ValueError):
                    fn('abc', start=a, end=b)
            for a, b in [(None, None), (0, True), (False, 2), (0, 2.0)]:
                with self.assertRaises(TypeError):
                    fn('abc', start=a, end=b)
            with self.assertRaises(ValueError):
                fn('\ud800', end=0)
        self.assertFalse(highlight('*a*', start=3))
        self.assertEqual(highlight('*a*', start=1), highlight('*a*')[1:])
        self.assertEqual(highlight('*a*', end=1), highlight('*a*')[:1])
        self.assertEqual(json.loads(highlight_json('*a*', start=1, end=2))['spans'],
                         [{'start': 1, 'end': 2, 'tags': ['markup.emphasis']}])

    def test_multiline_nesting(self):
        depth = 256
        marker = '**' * depth
        text = marker + 'a\n' * depth + 'b' + marker
        # Guard the number of intermediate objects without timing thresholds.
        _, captures = MarkdownParser()._parse_with_syntax(text)
        self.assertLess(len(captures), 6 * depth)
        spans = highlight(text)
        self.assertEqual(sum(s.tags == ('markup.strong',) for s in spans), depth + 1)
        text = '*a **b _c\nd\ne\nf_\ng\nh**\ni\nj*'
        spans = {text[s.start:s.end]: s.tags for s in highlight(text)}
        self.assertEqual(spans['e'], ('markup.strong', 'markup.emphasis'))
        self.assertEqual(spans['g'], ('markup.emphasis', 'markup.strong'))
        self.assertEqual(spans['i'], ('markup.emphasis',))


class SessionTests(TestCase):
    def test_local_reuse_and_reset(self):
        session = HighlightSession(spec=GITHUB)
        session.highlight('unchanged *a*\n\nold')
        text = '\ufeff> new\r\n\r\n> unchanged *a*'
        with patch.object(InlineParser, '_parse_fragment', autospec=True,
                          side_effect=InlineParser._parse_fragment) as parse:
            actual = session.highlight(text)
            self.assertEqual([call.args[1] for call in parse.call_args_list], ['new'])
            session.clear()
            parse.reset_mock()
            self.assertEqual(session.highlight(text), actual)
            self.assertEqual(parse.call_count, 2)
        self.assertEqual(actual, highlight(text, spec=GITHUB))

    def test_reproject_across_edits(self):
        session = HighlightSession(spec=GITHUB)
        for text in [
            '**a|b**', 'a|b\n-|-\n**a\\|b**|c', '# **a|b**', '> **a|b**',
            '- [x] **a|b**', 'title\n---', 'title\n\n---', 'title\n---',
            'foo | **bar**\nbaz', 'foo | **bar**\n-|-\nbaz',
            '~~~\n# **a|b**', '~~~\n~~~\n# **a|b**', '# **a|b**',
            '> ***one\r\n> two\r\n> three\r\n> four***', '***one\ntwo\nthree\nfour***',
        ]:
            full = highlight(text, spec=GITHUB)
            for start, end in [(0, 3), (2, len(text)), (0, len(text))]:
                self.assertEqual(session.highlight(text, start=start, end=end),
                                 clip(full, start, end))

    def test_distant_definitions(self):
        session = HighlightSession(spec=GITHUB)
        first = '[x][r] and [^n]'
        for suffix in ['', '[r]: /url', '[r]: /new\n\n[^n]: note', '[^n]: note', '',
                       '[^n]: /url', '[r]: /url', '']:
            text = first + '\n\n' + 'plain\n\n' * 30 + suffix
            full = highlight(text, spec=GITHUB)
            self.assertEqual(session.highlight(text, end=len(first)), clip(full, 0, len(first)))

    def test_conformance_edits(self):
        for spec in MarkdownSpec:
            session = HighlightSession(spec=spec)
            for case in COMMONMARK if spec == MarkdownSpec.COMMONMARK else GFM:
                text = case['markdown']
                with self.subTest(spec=spec, example=case['example']):
                    full = analyze(text, spec=spec).highlights
                    self.assertEqual(session.highlight(text), full)
                    a, b = len(text) // 4, len(text) * 3 // 4
                    self.assertEqual(session.highlight(text, start=a, end=b), clip(full, a, b))


class RangeCliTests(TestCase):
    def test_offsets_and_bad_ranges(self):
        text = '\ufeff# **猫🐈**\r\n'
        result = invoke_raw('highlight', '--start', '5', '--end', '7', data=text.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, (highlight_json(text, start=5, end=7) + '\n').encode())
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / 'output.json'
            out.write_bytes(b'keep')
            result = invoke_raw('highlight', '--end', '99', '-o', out, data=text.encode())
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(out.read_bytes(), b'keep')
