"""VFM 2.7.2 front matter, document options, AST and safety contracts."""
from dataclasses import replace
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import yamlgreipr

from mal_markdown import (
    Document, HighlightSession, HtmlRenderer, JsonSerializer, MarkdownParser, UnsupportedNodeError,
    VfmFrontMatterError, VfmOptions, analyze, dump_json, highlight, parse, parse_ast, parse_blocks,
    parse_json, render, render_html,
)
from mal_markdown.nodes import SourceSpan, SoftBreak, VfmFrontMatter
from tests.integration.test_cli import invoke_raw
from tests.integration.test_vfm_reference import FIXTURE
from audits.vfm.compare import output_options


def compact_document(html):
    """Ignore inter-block layout and heading IDs/classes owned by Phase 3.

    Inline whitespace, metadata attribute values and their order are preserved.
    """
    html = re.sub(r'<section class="level[1-6]">', '<section>', html)
    html = re.sub(r'<(h[1-6]) id="[^"]*">', r'<\1>', html)
    return re.sub(r'(?<=>)\n+(?=</?(?:html|head|body|meta|title|base|link|section|h[1-6]|p)\b)',
                  '', html).strip('\n')


class VfmPhase2Tests(unittest.TestCase):
    def test_reference_documents(self):
        ids = {
            'metadata-fragment', 'metadata-full', 'metadata-title-option', 'metadata-yaml-types',
            'metadata-empty', 'metadata-scalar', 'metadata-not-start', 'metadata-bom-crlf',
            'metadata-yaml-core', 'metadata-partial-priority', 'metadata-full-priority',
            'metadata-style-option', 'metadata-title-fallback', 'metadata-empty-title',
            'metadata-sequence', 'metadata-scalar-full', 'metadata-nonfinite-full',
            'metadata-close-suffix', 'metadata-close-space', 'metadata-invalid-settings',
            'metadata-rewrite-options', 'metadata-reserved', 'metadata-scalar-keys',
            'metadata-document-format', 'line-break-option', 'rewrite-option', 'rewrite-upstream',
        }
        cases = json.loads((FIXTURE / 'cases.json').read_text(encoding='utf-8'))
        expected = {r['id']: r for r in json.loads(
            (FIXTURE / 'expected.json').read_text(encoding='utf-8'))['results']}
        self.assertTrue(ids <= {c['id'] for c in cases})
        for case in cases:
            if case['id'] in ids:
                with self.subTest(id=case['id']):
                    actual = render(case['markdown'], spec='vfm', parse_spec='vfm',
                                    **output_options(case['options'], 'vfm'))
                    self.assertEqual(compact_document(actual),
                                     compact_document(expected[case['id']]['html']))

    def test_core_values_json_and_nonfinite(self):
        source = '---\nvalue: [42, null, .inf, -.inf, .nan]\n---\n# VFM'
        fixture = Path(__file__).resolve().parents[1] / 'fixtures' / 'ast_example_vfm.json'
        expected = json.loads(fixture.read_text(encoding='utf-8'))
        with patch.object(yamlgreipr, 'loads', wraps=yamlgreipr.loads) as loads:
            ast = parse_ast(source, spec='vfm')
            loads.assert_called_once()
            self.assertEqual(loads.call_args.kwargs['schema'], 'core')
        self.assertEqual(JsonSerializer().to_dict(ast), expected)
        self.assertEqual(json.loads(parse_json(source, spec='vfm')), expected)
        stream = io.StringIO()
        dump_json(source, stream, spec='vfm')
        self.assertEqual(json.loads(stream.getvalue()), expected)
        self.assertEqual(ast, parse_ast(source, spec='vfm'))
        node = ast.front_matter
        self.assertIsInstance(node, VfmFrontMatter)
        self.assertEqual(node.non_finite, {'/value/2': 'Infinity', '/value/3': '-Infinity',
                                          '/value/4': 'NaN'})
        with self.assertRaises(TypeError):
            node.non_finite['/value/0'] = 'NaN'
        expected['front_matter']['data']['value'].clear()
        self.assertEqual(node.data['value'], (42, None, None, None, None))
        self.assertEqual(replace(node, line=2).non_finite, node.non_finite)
        with self.assertRaises(ValueError):
            VfmFrontMatter('', {'x': 1}, non_finite={'/x': 'NaN'})
        with self.assertRaises(ValueError):
            VfmFrontMatter('', {'x': None}, non_finite={'/x~': 'NaN'})
        self.assertEqual(parse('---\n"a~/": .nan\n---', spec='vfm')['front_matter']
                         ['non_finite'], {'/a~0~1': 'NaN'})

    def test_root_types_and_empty_metadata(self):
        for body, value in (('', None), ('# comment\n', None), ('null\n', None),
                            ('word\n', 'word'), ('[1, 2]\n', [1, 2]), ('{}\n', {})):
            with self.subTest(body=body):
                source = '---\n' + body + '---\ntext'
                doc = parse(source, spec='vfm')
                self.assertEqual(doc['front_matter']['data'], value)
                self.assertEqual(doc['front_matter']['text'], body)
                self.assertEqual(doc['contents'][0]['contents'][0]['text'], 'text')
        self.assertEqual(parse('---\n.inf\n---', spec='vfm')['front_matter']['non_finite'],
                         {'': 'Infinity'})

    def test_recognition_and_line_positions(self):
        source = '\ufeff\r\n \t\r\n---\r\n猫: 42\r\n---suffix\r\n# Body'
        doc = parse_ast(source, spec='vfm', line_numbers=True)
        node = doc.front_matter
        self.assertEqual(node.text, '猫: 42\n')
        self.assertEqual(node.line, 3)
        self.assertEqual(node.source, SourceSpan(4, 17))
        self.assertEqual(doc.contents[0].line, 5)
        self.assertEqual(doc.contents[0].contents[0].text, 'suffix')
        self.assertEqual(doc.contents[1].line, 6)
        self.assertEqual(parse_blocks(source, spec='vfm', line_numbers=True).front_matter, node)
        result = analyze(source, spec='vfm', line_numbers=True)
        self.assertEqual(result.document, doc)
        self.assertEqual(result.highlights, highlight(source, spec='vfm'))
        markers = [source[s.start:s.end] for s in result.highlights
                   if 'punctuation.front_matter' in s.tags]
        self.assertEqual(markers, ['---', '---'])
        self.assertIn('猫', [source[s.start:s.end] for s in result.highlights
                            if 'yaml.mapping.key' in s.tags])
        for text in ('--- \ntitle: X\n---', ' ---\ntitle: X\n---',
                     'before\n\n---\ntitle: X\n---', '---\ntitle: X',
                     '---\ntitle: X\n ...', '> ---\n> title: X\n> ---'):
            with self.subTest(text=text):
                self.assertIsNone(parse_ast(text, spec='vfm').front_matter)
        self.assertIsNotNone(parse_ast('---\nx: y\n--- \t', spec='vfm').front_matter)

    def test_errors_and_cli_atomicity(self):
        for body in ('a: [', 'a: 1\na: 2', 'a: &a [*a]', 'a: !unknown tag',
                     'a: ' + '[' * 70 + ']' * 70):
            source = '\n---\n' + body + '\n---\nBody'
            for parser in (parse_ast, parse, highlight, analyze):
                with self.subTest(body=body, parser=parser.__name__):
                    with self.assertRaisesRegex(VfmFrontMatterError, 'line [0-9]+'):
                        parser(source, spec='vfm')
            self.assertIsNone(parse_ast(source.lstrip('\n'), spec='gfm-on-github').front_matter)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'out'
            target.write_text('existing', encoding='utf-8')
            for cmd in (('parse', '--spec', 'vfm'), ('highlight', '--spec', 'vfm'),
                        ('render', '--fragment', '--parse-spec', 'vfm', '--spec', 'vfm')):
                with self.subTest(cmd=cmd):
                    result = invoke_raw(*cmd, '-o', str(target), data=b'---\na: [\n---')
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn(b'invalid VFM front matter', result.stderr)
                    self.assertNotIn(b'Traceback', result.stderr)
                    self.assertEqual(target.read_text(encoding='utf-8'), 'existing')

    def test_metadata_is_separate_and_reusable(self):
        source = ('---\ntitle: example\nnotes: |\n  [a]: /hidden\n  ---\n'
                  '---\n[a]\n\n[b]: /visible')
        parser = MarkdownParser(spec='vfm')
        doc = parser.parse(source)
        self.assertEqual([item.label for item in doc.link_definitions], ['b'])
        self.assertEqual(doc.front_matter.data['notes'], '[a]: /hidden\n---\n')
        self.assertIsNone(parser.parse('body').front_matter)
        self.assertEqual(parser.parse(source), doc)
        session = HighlightSession(spec='vfm')
        self.assertEqual(session.highlight(source), highlight(source, spec='vfm'))
        updated = source.replace('example', 'new title')
        self.assertEqual(session.highlight(updated), highlight(updated, spec='vfm'))

    def test_settings_precedence_and_ast_separation(self):
        source = ('---\nvfm:\n  hardLineBreaks: false\n  partial: true\n'
                  '  math: false\n---\na\nb')
        doc = parse_ast(source, spec='vfm')
        self.assertIsInstance(doc.contents[0].contents[1], SoftBreak)
        renderer = HtmlRenderer(spec='vfm', vfm_options=VfmOptions(hard_line_breaks=True))
        self.assertEqual(renderer.render(doc, full_document=True), '<p>a\nb</p>')
        self.assertEqual(renderer.render(parse_ast('a\nb'), full_document=False),
                         '<p>a<br>\nb</p>')
        self.assertEqual(render_html(doc, spec='vfm', full_document=False), '<p>a\nb</p>')
        with self.assertRaises(UnsupportedNodeError):
            render_html(doc, spec='gfm-on-github', unsupported='error', full_document=False)
        self.assertEqual(render_html(doc, spec='gfm-on-github', unsupported='ignore',
                                     full_document=False), '<p>a<wbr>b</p>')
        github = parse_ast('---\ntitle: GitHub\n---\nBody', spec='gfm-on-github')
        self.assertIn('<title>GitHub</title>', render_html(github, spec='vfm', full_document=True))

    def test_safe_metadata_projection(self):
        source = '''---
title: '<script>alert(1)</script>'
html: {class: inner, onload: evil(), data-theme: dark, style: 'color:red'}
body: {class: body, onclick: evil()}
class: root
lang: ja
base: {href: 'javascript:evil()'}
meta: [{http-equiv: refresh, content: '0;url=https://bad.invalid'}]
link: [{rel: stylesheet, href: 'javascript:evil()'}, {rel: import, href: bad.html}]
script: [{src: evil.js}]
style: <script>bad</script>
head: <script>bad</script>
vfm: {allowRawHtml: true}
---
<script>alert(1)</script>
'''
        doc = parse_ast(source, spec='vfm')
        self.assertIn('script', doc.front_matter.data)
        for raw in (False, True):
            html = render_html(doc, spec='vfm', full_document=True, allow_raw_html=raw,
                               unsupported='error')
            self.assertIn('<title>&lt;script&gt;alert(1)&lt;/script&gt;</title>', html)
            self.assertIn('class="root inner"', html)
            self.assertIn('class="root body"', html)
            self.assertIn('data-theme="dark"', html)
            for danger in ('<script', 'javascript:', 'onload=', 'onclick=', 'style=',
                           'http-equiv=', 'evil.js', 'rel="import"'):
                self.assertNotIn(danger, html)

    def test_cli_options_and_validation(self):
        result = invoke_raw('render', '--full', '--spec', 'vfm', '--parse-spec', 'vfm',
                            '--language', 'ja', '--style', 'book.css', '--hard-line-breaks',
                            '--rewrite-extension', '.adoc', data=b'a\nb [c](c.adoc)')
        self.assertEqual(result.returncode, 0, result.stderr)
        for piece in (b'<html lang="ja">', b'href="book.css"', b'a<br>\nb', b'href="c.html"'):
            self.assertIn(piece, result.stdout)
        self.assertEqual(invoke_raw('render', '--fragment', '--spec', 'gfm',
                                    '--hard-line-breaks', data=b'a').returncode, 2)
        with self.assertRaises(TypeError):
            VfmOptions(hard_line_breaks=1)
        with self.assertRaises(TypeError):
            VfmOptions(style=('good.css', 1))
        with self.assertRaises(TypeError):
            HtmlRenderer(spec='vfm', vfm_options={})
        with self.assertRaises(ValueError):
            HtmlRenderer(spec='gfm', vfm_options=VfmOptions())

    def test_document_without_title(self):
        html = render_html(Document(), spec='vfm', full_document=True)
        self.assertNotIn('<title>', html)
        self.assertIn('<body></body>', html)
        self.assertEqual(render('text', spec='vfm', full_document=False, title='ignored'),
                         '<p>text</p>')
        self.assertIn('<title>Fallback</title>', render(
            '---\nvfm: {partial: false}\n---\nText', spec='vfm', parse_spec='vfm',
            full_document=False, title='Fallback'))
        with self.assertRaises(ValueError):
            render_html(Document(), spec='gfm', full_document=True)
