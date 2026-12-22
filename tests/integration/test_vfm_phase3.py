"""Pinned VFM 2.7.2 reference comparisons and Phase 3 extension contracts."""
from dataclasses import FrozenInstanceError, fields, replace
import json
import re
import unittest

from mal_markdown import (
    HighlightSession, HtmlRenderer, UnsupportedNodeError, VfmSafetyOverrides, VfmOptions,
    analyze, highlight, parse, parse_ast, parse_inlines, render, render_html,
)
from mal_markdown.nodes import (
    GitHubYamlFrontMatter, Heading, Ruby, Section, VfmYamlFrontMatter,
    YamlFrontMatter, VfmFrontMatter,
)
from tests.integration.test_cli import invoke_raw
from tests.integration.test_vfm_reference import FIXTURE

# Only known block-boundary formatting and equivalent character references.
# Do not unescape arbitrary text or change heading IDs/attributes.
_TAG = r'(?:html|head|body|meta|base|link|script|section|h[1-6]|p|blockquote|div|ul|ol|li|pre)'
def compact(html):
    html = html.replace('&#x26;', '&amp;').replace('&#x22;', '&quot;')
    return re.sub(r'(?<=>)\n+(?=</?' + _TAG + r'\b)', '', html.strip('\n'))


def output(source, **kwargs):
    return render(source, parse_spec='vfm', spec='vfm', **{
        'full_document': False, **kwargs,
    })


class VfmPhase3Tests(unittest.TestCase):
    def test_pinned_reference(self):
        cases = json.loads((FIXTURE / 'cases.json').read_text(encoding='utf-8'))
        expected = {r['id']: r['html'] for r in json.loads(
            (FIXTURE / 'expected.json').read_text(encoding='utf-8'))['results'] if 'html' in r}
        ids = {'doc-section', 'doc-ruby', 'doc-ruby-escape'}
        for case in cases:
            name = case['id']
            if name in ids or (case['group'] in ('ruby', 'attribute', 'section')
                               and name != 'phase3-safety-opt-in'):
                with self.subTest(case=name):
                    self.assertEqual(compact(output(case['markdown'], allow_raw_html=name == 'phase3-raw-boundary')),
                                     compact(expected[name]))
            elif name == 'phase3-safety-opt-in':
                with self.subTest(case=name):
                    safety = VfmSafetyOverrides(allow_unfiltered_raw_html=True, allow_scripts=True,
                                              allow_unsafe_attributes=True, allow_unsafe_urls=True)
                    self.assertEqual(compact(output(case['markdown'], full_document=True,
                                                    allow_raw_html=True,
                                                    vfm_safety_overrides=safety)),
                                     compact(expected[name]))

    def test_ruby_ast_highlights_and_profiles(self):
        source = '# {**語**|ご}\r\n\r\n{a\\|b|<&"}'
        doc = parse_ast(source, spec='vfm', line_numbers=True)
        ruby = doc.contents[0].heading[0]
        self.assertIsInstance(ruby, Ruby)
        self.assertEqual(ruby.reading, 'ご')
        self.assertEqual(ruby.contents[0].line, 1)
        self.assertEqual(doc.contents[0].heading_attributes['id'], '語')
        result = analyze(source, spec='vfm', line_numbers=True)
        self.assertEqual(result.document, doc)
        self.assertEqual(result.highlights, highlight(source, spec='vfm'))
        spans = {tag: [source[s.start:s.end] for s in result.highlights if tag in s.tags]
                 for tag in ('ruby.reading', 'markup.strong', 'punctuation.ruby')}
        self.assertEqual(spans['ruby.reading'], ['ご', '<&"'])
        self.assertEqual(spans['markup.strong'], ['語'])
        self.assertEqual(spans['punctuation.ruby'], ['{', '|', '}', '{', '|', '}'])
        self.assertIn('<rt>&lt;&amp;&quot;</rt>', output(source))
        session = HighlightSession(spec='vfm')
        self.assertEqual(session.highlight(source), result.highlights)
        updated = source.replace('語', '漢字')
        self.assertEqual(session.highlight(updated), highlight(updated, spec='vfm'))
        # Identical normalized cell and paragraph text use different ruby rules.
        cell = '| a | b |\n| - | - |\n| {字\\|じ} | x |'
        mixed = cell + '\n\n{字|じ}'
        self.assertEqual(session.highlight(cell), highlight(cell, spec='vfm'))
        self.assertEqual(session.highlight(mixed), highlight(mixed, spec='vfm'))
        for spec in ('commonmark', 'gfm', 'gfm-on-github'):
            self.assertEqual(parse_inlines('{字|じ}', spec=spec)[0].text, '{字|じ}')
            with self.assertRaises(UnsupportedNodeError):
                render_html(doc, spec=spec, full_document=False, unsupported='error')

    def test_attributes_ast_and_source(self):
        source = '# H\r\n{#MyID .title}\r\n\r\n**x**{.important} [a](/x){data-k="A B"}'
        ast = parse_ast(source, spec='vfm', line_numbers=True)
        section = ast.contents[0]
        self.assertEqual(section.heading_attributes, {'id': 'MyID', 'class': 'title'})
        self.assertEqual(section.heading[0].line, 1)
        with self.assertRaises(TypeError):
            section.heading_attributes['id'] = 'changed'
        strong = section.contents[0].contents[0]
        self.assertEqual(strong.attributes, {'class': 'important'})
        self.assertEqual(strong.line, 4)
        self.assertEqual(replace(strong).attributes, strong.attributes)
        self.assertEqual([source[s.start:s.end] for s in highlight(source, spec='vfm')
                          if 'punctuation.attribute' in s.tags],
                         ['{#MyID .title}', '{.important}', '{data-k="A B"}'])
        self.assertEqual(parse_ast('*a*{.b}', spec='commonmark').contents[0].contents[1].text,
                         '{.b}')
        self.assertEqual(output('**not closed{.x}'), '<p>**not closed{.x}</p>')
        self.assertEqual(output('[x](/x) {.a}'), '<p><a href="/x">x</a> {.a}</p>')
        self.assertEqual(output('# *A*{.x}'),
                         '<section class="level1"><h1 id="a"><em class="x">A</em></h1></section>')
        self.assertEqual(output('# *A* {.x}'),
                         '<section class="level1"><h1 id="a-x"><em>A</em> {.x}</h1></section>')
        self.assertEqual(output('[a](x){epub:type=noteref}'),
                         '<p><a href="x" epub:type="noteref">a</a></p>')

    def test_sections_and_unique_ids_are_document_local(self):
        source = '# A\n\n## B\n\n### C\n\n##\n\nText\n\n## D ##\n\n> # Q\n\n# A'
        doc = parse_ast(source, spec='vfm', line_numbers=True)
        first, last = doc.contents
        self.assertIsInstance(first, Section)
        self.assertEqual(first.heading_attributes['id'], 'a')
        self.assertEqual(last.heading_attributes['id'], 'a-1')
        child = first.contents[0]
        self.assertIsInstance(child, Section)
        self.assertEqual(child.source.end, source.index('##\n\nText') + 3)
        self.assertIsInstance(first.contents[2], Heading)
        self.assertTrue(first.contents[2].standalone)
        self.assertIsInstance(first.contents[3].contents[0], Heading)
        self.assertEqual(parse_ast('# A', spec='vfm').contents[0].heading_attributes['id'], 'a')
        self.assertEqual(parse_ast('# A').contents[0].heading_attributes, {})

    def test_front_matter_names_and_legacy_imports(self):
        self.assertIs(YamlFrontMatter, GitHubYamlFrontMatter)
        self.assertIs(VfmFrontMatter, VfmYamlFrontMatter)
        source = '---\nx: y\n---\nBody'
        self.assertEqual(parse(source, spec='gfm-on-github')['front_matter']['type'],
                         'github_yaml_front_matter')
        self.assertEqual(parse(source, spec='vfm')['front_matter']['type'], 'vfm_yaml_front_matter')

    def test_separate_opt_ins_and_no_yaml_escalation(self):
        source = '''---
script: [{src: evil.js}]
html: {onload: "evil()", style: "color:red"}
meta: [{http-equiv: refresh, content: "0;url=x"}]
vfm: {allow_scripts: true, allow_unsafe_urls: true, allowRawHtml: true}
---
[x](javascript:evil) [a](/a){style="color:red" onclick="evil()"}
<script>evil()</script>
'''
        safe = output(source, full_document=True, allow_raw_html=True)
        self.assertNotIn('<script', safe)
        self.assertNotIn('onload=', safe)
        self.assertNotIn('style=', safe)
        self.assertNotIn('http-equiv=', safe)
        self.assertIn('href=""', safe)
        scripts = output(source, full_document=True, vfm_safety_overrides=VfmSafetyOverrides(
            allow_scripts=True))
        self.assertIn('<script src="evil.js"></script>', scripts)
        self.assertNotIn('onload=', scripts)
        self.assertNotIn('<script>evil()</script>', scripts)
        attrs = output(source, full_document=True, vfm_safety_overrides=VfmSafetyOverrides(
            allow_unsafe_attributes=True))
        self.assertIn('onload="evil()"', attrs)
        self.assertIn('style="color:red"', attrs)
        self.assertIn('http-equiv="refresh"', attrs)
        self.assertNotIn('onclick=', attrs)  # rejected by upstream Markdown attribute parser
        self.assertNotIn('javascript:', attrs)
        urls = output(source, vfm_safety_overrides=VfmSafetyOverrides(allow_unsafe_urls=True))
        self.assertIn('href="javascript:evil"', urls)
        raw = VfmSafetyOverrides(allow_unfiltered_raw_html=True)
        self.assertNotIn('<script>', output(source, vfm_safety_overrides=raw))
        self.assertIn('<script>evil()</script>', output(source, allow_raw_html=True,
                                                       vfm_safety_overrides=raw))
        with self.assertRaises(ValueError):
            HtmlRenderer(spec='gfm', vfm_safety_overrides=raw)
        with self.assertRaises(TypeError):
            VfmSafetyOverrides(allow_scripts=1)
        self.assertIsInstance(VfmOptions(), VfmOptions)

    def test_safety_overrides_public_contract(self):
        import mal_markdown
        from mal_markdown import renderers
        from mal_markdown.renderers.vfm.safety import VfmSafetyOverrides as SafetyOverrides

        self.assertIs(mal_markdown.VfmSafetyOverrides, SafetyOverrides)
        self.assertIs(renderers.VfmSafetyOverrides, SafetyOverrides)
        self.assertNotIn('VfmSafetyOptions', mal_markdown.__all__)
        self.assertFalse(hasattr(mal_markdown, 'VfmSafetyOptions'))
        self.assertFalse(hasattr(renderers, 'VfmSafetyOptions'))
        configured = VfmSafetyOverrides()
        self.assertTrue(all(getattr(configured, field.name) is False
                            for field in fields(configured)))
        with self.assertRaises(FrozenInstanceError):
            configured.allow_scripts = True
        with self.assertRaises(TypeError):
            HtmlRenderer(spec='vfm', vfm_options=configured)
        with self.assertRaises(TypeError):
            HtmlRenderer(spec='vfm', vfm_safety_overrides=VfmOptions())
        with self.assertRaises(TypeError):
            HtmlRenderer(spec='vfm', vfm_safety_options=configured)
        with self.assertRaises(TypeError):
            render('x', spec='vfm', full_document=False, vfm_safety_options=configured)
        with self.assertRaises(TypeError):
            render_html(parse_ast('x'), spec='vfm', full_document=False,
                        vfm_safety_options=configured)
        source = ('---\nscript: [{src: script.js}]\n'
                  'vfm: {safety_overrides: {allow_scripts: true}}\n'
                  '---\nText')
        self.assertNotIn('<script', output(source, full_document=True))
        self.assertIn('<script src="script.js"></script>', output(
            source, full_document=True, vfm_safety_overrides=VfmSafetyOverrides(
                allow_scripts=True)))

    def test_cli_flags(self):
        cmd = ('render', '--fragment', '--parse-spec', 'vfm', '--spec', 'vfm')
        result = invoke_raw(*cmd, '--allow-raw-html', '--vfm-allow-unfiltered-raw-html',
                            data=b'<script>evil()</script>')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'<script>evil()</script>', result.stdout)
        result = invoke_raw('render', '--fragment', '--vfm-allow-scripts', data=b'x')
        self.assertNotEqual(result.returncode, 0)

    def test_yaml_compatibility_documented_differences(self):
        source = '---\nx: 0b101\nn: 9007199254740993\n---\nBody'
        data = parse(source, spec='vfm')['front_matter']['data']
        self.assertEqual(data, {'x': '0b101', 'n': 9007199254740993})
        # Do not coerce Yamlgreipr's YAML 1.2 Core values to JS numbers.
        self.assertIn('content="0b101"', output(source, full_document=True))

    def test_many_failed_ruby_candidates(self):
        text = '{' * 10000 + 'a'
        self.assertEqual(parse_inlines(text, spec='vfm')[0].text, text)
