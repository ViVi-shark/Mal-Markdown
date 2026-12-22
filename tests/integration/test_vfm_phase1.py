"""VFM base profile, using the pinned VFM 2.7.2 reference corpus."""
import json
import re
import unittest

from mal_markdown import (
    HtmlRenderer, MarkdownParser, MarkdownSpec, RenderSpec, UnsupportedNodeError,
    analyze, highlight, highlight_json, parse, parse_ast, parse_blocks, parse_inlines,
    render, render_html,
)
from mal_markdown.nodes import CodeBlock, Paragraph, Table, Text
from mal_markdown.parser import ParseContext
from tests.integration.test_cli import invoke_raw
from tests.integration.test_vfm_reference import FIXTURE


# Normalize only the newlines between block elements in these particular cases.
# Never remove text whitespace, attribute values or inline soft line breaks.
def compact_blocks(html):
    return re.sub(r'(?<=>)\n+(?=</?(?:ol|ul|li|p|blockquote|table|thead|tbody|tr|th|td)\b)',
                  '', html.lstrip('\n'))


class VfmPhase1Tests(unittest.TestCase):
    def test_reference_base_cases(self):
        cases = json.loads((FIXTURE / 'cases.json').read_text(encoding='utf-8'))
        reference = {r['id']: r['html'] for r in json.loads(
            (FIXTURE / 'expected.json').read_text(encoding='utf-8'))['results']
                     if 'html' in r}
        ids = {'plain', 'list', 'strikethrough', 'autolinks', 'github-only',
               'cjk-emphasis', 'link-reference', 'table-extra', 'table-align',
               'table-ruby', 'line-break-default', 'rewrite-default'}
        self.assertTrue(ids <= {c['id'] for c in cases})
        for case in cases:
            if case['id'] in ids:
                with self.subTest(case=case['id']):
                    actual = render(case['markdown'], parse_spec='vfm', spec='vfm',
                                    full_document=False)
                    self.assertEqual(actual, compact_blocks(reference[case['id']]))

    def test_independent_parse_and_render_profiles(self):
        self.assertEqual(MarkdownSpec.VFM, 'vfm')
        self.assertEqual(RenderSpec.VFM, 'vfm')
        text = '~one~ ~~two~~'
        doc = parse_ast(text, spec='VFM')
        self.assertEqual(render_html(doc, spec='gfm', full_document=False),
                         '<p>~one~ <s>two</s></p>')
        self.assertEqual(render_html(parse_ast(text, spec='gfm'), spec='VFM',
                                     full_document=False), '<p><del>one</del> <del>two</del></p>')
        self.assertEqual(render_html(parse_ast(text), spec='vfm', full_document=False),
                         '<p>~one~ ~~two~~</p>')
        with self.assertRaises(UnsupportedNodeError):
            render('[^n]\n\n[^n]: note', parse_spec='gfm-on-github',
                   spec='vfm', full_document=False, unsupported='error')

    def test_table_paragraph_and_positions(self):
        source = 'a | b\n-- | --\n1 | 2 | 3\nx'
        doc = parse_ast(source, spec='vfm', line_numbers=True)
        table, paragraph = doc.contents
        self.assertIsInstance(table, Table)
        self.assertEqual(len(table.contents), 2)
        self.assertEqual(table.contents[-1].line, 3)
        self.assertEqual(paragraph, Paragraph((Text('x', line=4),),
                                              source=paragraph.source, line=4))
        self.assertEqual(len(parse_ast(source, spec='gfm').contents), 1)
        self.assertFalse(any(isinstance(n, Table) for n in
                             parse_ast('| a\n| -', spec='vfm').contents))

    def test_locations_and_highlights(self):
        text = '~one~ ~~two~~ ~~~three~~~\r\nあ_い_う'
        result = analyze(text, spec='vfm', line_numbers=True)
        self.assertEqual(result.document, parse_ast(text, spec='vfm', line_numbers=True))
        self.assertEqual(result.highlights, highlight(text, spec='vfm'))
        markers = [text[s.start:s.end] for s in result.highlights
                   if 'punctuation.strikethrough' in s.tags]
        self.assertEqual(markers, ['~~'] * 4)
        self.assertEqual([text[s.start:s.end] for s in result.highlights
                          if 'markup.emphasis' in s.tags], ['い'])
        html = render_html(result.document, full_document=False, spec='vfm',
                           line_numbers=True)
        self.assertIn('<del data-source-line="1">two</del>', html)
        self.assertIn('<em data-source-line="2">い</em>', html)
        self.assertEqual(render('abc_def_ghi', parse_spec='vfm', spec='vfm',
                                full_document=False), '<p>abc_def_ghi</p>')

    def test_breaks_and_code(self):
        source = 'a\nb  \nc\\\nd'
        self.assertEqual(render(source, parse_spec='vfm', spec='vfm', full_document=False),
                         '<p>a\nb<br>\nc<br>\nd</p>')
        doc = parse_ast('~~~math\nx\n~~~', spec='vfm')
        self.assertIsInstance(doc.contents[0], CodeBlock)
        self.assertEqual(render_html(doc, spec='vfm', full_document=False),
                         '<pre class="language-math"><code class="language-math">x</code></pre>')

    def test_raw_html_policy(self):
        source = '<script>alert(1)</script>\n\n<iframe src="about:blank"></iframe>'
        doc = parse_ast(source, spec='vfm')
        self.assertEqual(render_html(doc, spec='vfm', full_document=False), '')
        html = render_html(doc, spec='vfm', full_document=False, allow_raw_html=True)
        self.assertIn('&lt;script>', html)
        self.assertIn('&lt;iframe ', html)
        self.assertNotIn('<script>', html)

    def test_context_and_reuse(self):
        context = ParseContext(spec='vfm')
        parse_blocks('[key]: /target', context=context)
        self.assertEqual(parse_inlines('[key]', context=context)[0].destination, '/target')
        with self.assertRaises(ValueError):
            parse_inlines('x', context=context, spec='gfm')
        parser = MarkdownParser(spec='vfm')
        self.assertNotEqual(parser.parse('~x~'), parser.parse('~x~', spec='gfm'))
        self.assertEqual(parser.parse('~x~'), parse_ast('~x~', spec='vfm'))

    def test_cli_and_full_html(self):
        source = '~~猫~~'
        for command, options, expected in (
            ('parse', ('--spec', 'VFM'), parse(source, spec='vfm')),
            ('highlight', ('--spec', 'VFM'), json.loads(highlight_json(source, spec='vfm'))),
            ('render', ('--parse-spec', 'VFM', '--spec', 'vfm', '--fragment'),
             '<p><del>猫</del></p>'),
        ):
            with self.subTest(command=command):
                result = invoke_raw(command, *options, data=source.encode())
                self.assertEqual(result.returncode, 0, result.stderr)
                text = result.stdout.decode()
                self.assertEqual(text if command == 'render' else json.loads(text), expected)
        renderer = HtmlRenderer(spec='vfm', pretty=True)
        doc = parse_ast('# ~~題~~\n\n- [x] 完了', spec='vfm')
        self.assertEqual(renderer.document_title(doc), '題')
        html = renderer.render(doc, full_document=True)
        self.assertIn('<title>題</title>', html)
        self.assertIn('class="contains-task-list"', html)
