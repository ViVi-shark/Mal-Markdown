"""GitHub-only YAML metadata across the parser, projections and CLI."""
import io
import json
import unittest
from unittest.mock import patch

import yamlgreipr

from mal_markdown import (
    Document, HighlightSession, JsonSerializer, MarkdownParser, UnsupportedNodeError,
    analyze, dump_json, highlight, parse, parse_ast, parse_blocks, parse_json, render, render_html,
)
from mal_markdown.nodes import SourceSpan, GitHubYamlFrontMatter
from tests.integration.test_cli import invoke_raw

SPEC = 'gfm-on-github'
SAMPLE = '---\ntitle: Blogging Like a Boss\ntags: [a, b]\n---\n# Body'


class FrontMatterTests(unittest.TestCase):
    def test_metadata_is_separate_from_blocks_and_definitions(self):
        body = ('title: "**hello** :smile: $x$"\nnotes: |\n  [a]: /hidden\n'
                '  [^n]: hidden\n  ---\n')
        source = '---\n' + body + '---\n# Heading\n\n[a] [^n]\n\n[b]: /ok\n'
        raw = parse_blocks(source, spec=SPEC, line_numbers=True)
        doc = parse_ast(source, spec=SPEC, line_numbers=True)
        self.assertEqual(raw.front_matter, doc.front_matter)
        self.assertEqual(doc.front_matter.text, body)
        self.assertEqual(doc.front_matter.source, SourceSpan(0, source.index('# Heading')))
        self.assertEqual(doc.front_matter.line, 1)
        self.assertEqual(doc.front_matter.data['notes'], '[a]: /hidden\n[^n]: hidden\n---\n')
        self.assertEqual(doc.footnotes, ())
        self.assertEqual([item.label for item in doc.link_definitions], ['b'])
        self.assertEqual(list(raw.references), ['b'])
        section, = doc.contents
        self.assertEqual(section.line, 8)
        self.assertEqual(section.contents[0].line, 10)
        self.assertEqual(section.contents[0].contents[0].text, '[a] [^n]')

    def test_modes_and_parser_reuse(self):
        parser = MarkdownParser(spec=SPEC)
        self.assertIsNotNone(parser.parse(SAMPLE).front_matter)
        for spec in ('commonmark', 'gfm'):
            doc = parser.parse(SAMPLE, spec=spec)
            self.assertIsNone(doc.front_matter)
            self.assertEqual(doc.contents[0].type, 'thematic_break')
            self.assertNotIn('front_matter', parse(SAMPLE, spec=spec))
        self.assertIsNone(parser.parse('body').front_matter)
        self.assertEqual(parser.parse(SAMPLE).front_matter.data['tags'], ('a', 'b'))

    def test_only_a_complete_document_prefix(self):
        for source in ('\n' + SAMPLE, ' ' + SAMPLE, 'x\n' + SAMPLE,
                       '> ---\n> title: hello\n> ---', '- ---\n  a: 1\n  ---',
                       '---\nx: y', '----\nx: y\n---', '---\nx: y\n----',
                       '---\nx: y\n ---', '---\nx: y\n--- # end', '---\nx: y\n...',
                       '--- yaml\nx: y\n---', '+++\nx: y\n+++'):
            with self.subTest(source=source):
                self.assertEqual(parse(source, spec=SPEC), parse(source, spec='gfm'))
        doc = parse_ast('---\nx: 1\n---\n---\ny: 2\n---', spec=SPEC)
        self.assertEqual(doc.front_matter.data, {'x': 1})
        self.assertEqual(doc.contents[0].type, 'thematic_break')

    def test_empty_comments_and_eof(self):
        for body in ('', '\n', '# note\n', '{}\n'):
            source = '--- \t\n' + body + '---\t'
            doc = parse_ast(source, spec=SPEC)
            self.assertEqual(doc.front_matter.data, {})
            self.assertEqual(doc.front_matter.source.end, len(source))
            self.assertEqual(doc.contents, ())
            self.assertEqual(render_html(doc, full_document=False, spec=SPEC), '')

    def test_invalid_or_unrepresentable_metadata_rolls_back(self):
        for body in ('invalid: [', 'a: 1\na: 2', 'title', '- a\n- b', 'null', '1: a',
                     'a: &a [*a]', 'a: .inf', 'a: .nan', 'key: !unknown tag',
                     'a: ' + '[' * 70 + ']' * 70):
            source = f'---\n{body}\n---\n# Body'
            with self.subTest(body=body):
                result = analyze(source, spec=SPEC)
                self.assertIsNone(result.document.front_matter)
                self.assertEqual(result.document, parse_ast(source, spec='gfm'))
                self.assertEqual(result.highlights, highlight(source, spec='gfm'))
                self.assertEqual(result.document, parse_ast(source, spec=SPEC))

    def test_yaml_core_values_aliases_and_json_copy(self):
        source = ('---\nvalues: &v [on, yes, 012, 1.25, true, false, null]\n'
                  'nested: {copy: *v}\n---')
        expected = ['on', 'yes', 12, 1.25, True, False, None]
        with patch.object(yamlgreipr, 'loads', wraps=yamlgreipr.loads) as loads:
            doc = parse_ast(source, spec=SPEC)
            loads.assert_called_once()
        data = JsonSerializer().to_dict(doc)
        self.assertEqual(data['front_matter']['data']['values'], expected)
        buf = io.StringIO()
        dump_json(source, buf, spec=SPEC)
        self.assertEqual(buf.getvalue(), parse_json(source, spec=SPEC))
        self.assertEqual(json.loads(buf.getvalue()), data)
        data['front_matter']['data']['nested']['copy'].clear()
        self.assertEqual(data['front_matter']['data']['values'], expected)
        self.assertEqual(doc.front_matter.data['nested']['copy'], tuple(expected))
        self.assertEqual(hash(doc), hash(parse_ast(source, spec=SPEC)))

    def test_manual_metadata_validation(self):
        original = {'x': [{'key': True}]}
        node = GitHubYamlFrontMatter('x: [{key: true}]\n', original)
        original['x'].clear()
        self.assertTrue(node.data['x'][0]['key'])
        with self.assertRaises(TypeError):
            node.data['x'][0]['key'] = False
        with self.assertRaises(TypeError):
            Document(front_matter={})
        with self.assertRaises(TypeError):
            GitHubYamlFrontMatter('', {'bad': object()})
        with self.assertRaises(ValueError):
            GitHubYamlFrontMatter('', {'large': ['a' * 1000] * 1000})

    def test_html_and_cli(self):
        expected = ('<table><tbody><tr><th>title</th><td>Blogging Like a Boss</td></tr>'
                    '<tr><th>tags</th><td><table><tbody><tr><td>a</td><td>b</td></tr>'
                    '</tbody></table></td></tr></tbody></table><section><h1>Body</h1></section>')
        doc = parse_ast(SAMPLE, spec=SPEC)
        self.assertEqual(render_html(doc, spec=SPEC, full_document=False), expected)
        result = invoke_raw('render', '--fragment', '--parse-spec', SPEC, '--spec', SPEC,
                            data=SAMPLE.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode().rstrip('\n'), expected)
        for spec in ('commonmark', 'gfm'):
            with self.assertRaises(UnsupportedNodeError):
                render_html(doc, spec=spec, full_document=False, unsupported='error')

    def test_metadata_is_always_escaped(self):
        source = ('---\n"<key>": {x: "<b>& :smile: **x**", flag: false, n: null}\n'
                  '---\n# Hello')
        html = render(source, spec=SPEC, parse_spec=SPEC, full_document=True,
                      pretty=True, line_numbers=True, allow_raw_html=True)
        for fragment in ('<table data-source-line="1">', '<th>&lt;key&gt;</th>',
                         '<td>&lt;b&gt;&amp; :smile: **x**</td>', '<td>false</td>', '<td></td>',
                         '<title>Hello</title>', 'data-source-line="4"'):
            self.assertIn(fragment, html)

    def test_highlight_coordinates_and_edits(self):
        source = '\ufeff---\t\r\n猫: 123 # hi\r\n---\r# body'
        with patch.object(yamlgreipr, 'analyze', wraps=yamlgreipr.analyze) as decode:
            result = analyze(source, spec=SPEC, line_numbers=True)
            decode.assert_called_once()
        self.assertEqual(result.document.contents[0].line, 4)
        self.assertEqual(result.document.front_matter.text, '猫: 123 # hi\n')
        self.assertEqual(result.highlights, highlight(source, spec=SPEC))
        pieces = [(source[s.start:s.end], s.tags) for s in result.highlights]
        self.assertEqual(pieces[:6], [
            ('---', ('punctuation.front_matter',)),
            ('猫', ('yaml.mapping.key', 'yaml.string.plain')),
            (':', ('yaml.punctuation.mapping',)), ('123', ('yaml.number.integer',)),
            ('# hi', ('yaml.comment',)), ('---', ('punctuation.front_matter',)),
        ])
        session = HighlightSession(spec=SPEC)
        start = source.index('2')
        span, = session.highlight(source, start=start, end=start + 1)
        self.assertEqual((span.start, span.end, span.tags), (start, start + 1, pieces[3][1]))
        for edit in (source.replace('123', '['), source, source[4:], source):
            self.assertEqual(session.highlight(edit), highlight(edit, spec=SPEC))
