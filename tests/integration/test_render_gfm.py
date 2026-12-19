"""Output rules for the published GFM specification and GitHub extensions."""
from concurrent.futures import ThreadPoolExecutor
from html import escape
import re
import unittest

from mal_markdown import (
    HtmlRenderer, MarkdownSpec, RenderSpec, UnsupportedNodeError, UnsupportedNodeWarning,
    code_math, parse_ast, render, render_html,
)
from mal_markdown.nodes import (
    Document, Emoji, FootnoteDefinition, FootnoteReference, HtmlBlock, Paragraph, Text,
)
from mal_markdown.parser.gfm_on_github.emoji_names import NAMES
from mal_markdown.renderers.gfm_on_github.emoji_data import EMOJI
from tests.conformance.test_gfm import CASES, combined_html
from .test_cli import invoke_raw


def github(source, **options):
    return render(source, parse_spec='gfm-on-github', spec='gfm-on-github',
                  full_document=False, **options)


def compact(value):
    # Remove formatting at block boundaries, not whitespace inside code or cells.
    value = re.sub(r'(</?(?:blockquote|ul|ol|li|h[1-6]|hr|table|thead|tbody|tr)>'
                   r'|</(?:p|pre|td|th)>|<ol start="\d+">)\n', r'\1', value)
    return re.sub(r'\n(?=<(?:blockquote|[ou]l|pre|hr|h[1-6]|table)\b)', '', value)


class GfmRendering(unittest.TestCase):
    def test_profiles_independent(self):
        doc = parse_ast('~~gone~~', spec='gfm')
        for spec in ('GFM', MarkdownSpec.GFM, 'GFM on GitHub', 'gfm_on_github',
                     RenderSpec.GFM_ON_GITHUB):
            self.assertEqual(render_html(doc, spec=spec, full_document=False), '<p><s>gone</s></p>')
        self.assertEqual(render('~~gone~~', spec='gfm', full_document=False), '<p>~~gone~~</p>')
        with self.assertRaisesRegex(UnsupportedNodeError, 'Strikethrough'):
            render(doc, full_document=False, unsupported='error')

    def test_table_and_task_lists(self):
        doc = parse_ast('A|B\n:-|-:\n*x*|~~y~~\n\n- [x] yes\n- [ ] no', spec='gfm')
        expected = ('<table><thead><tr><th align="left">A</th><th align="right">B</th>'
                    '</tr></thead><tbody><tr><td align="left"><em>x</em></td>'
                    '<td align="right"><s>y</s></td></tr></tbody></table>'
                    '<ul><li><input type="checkbox" disabled checked> yes</li>'
                    '<li><input type="checkbox" disabled> no</li></ul>')
        for spec in (RenderSpec.GFM, RenderSpec.GFM_ON_GITHUB):
            renderer = HtmlRenderer(spec=spec, unsupported='error')
            self.assertEqual(renderer.render(doc, full_document=False), expected)
        self.assertEqual(github('a|b\n-|-'),
                         '<table><thead><tr><th>a</th><th>b</th></tr></thead></table>')
        self.assertIn('<li><p><input type="checkbox" disabled> a</p></li>',
                      github('- [ ] a\n\n- [x] b'))

    def test_line_numbers_and_pretty(self):
        out = github('A|B\n-:|-\na|~~b~~\n\n- [x] task', line_numbers=True, pretty=True)
        self.assertIn('<table data-source-line="1">\n  <thead>\n    <tr data-source-line="1">', out)
        self.assertIn('<td align="right" data-source-line="3">a</td>', out)
        self.assertIn('<td data-source-line="3"><s data-source-line="3">b</s></td>', out)
        self.assertIn('<input type="checkbox" disabled checked data-source-line="5">', out)

    def test_filter_raw_html_from_any_source(self):
        html = '<div><i>a</i><ScRiPt>x</ScRiPt><script-info></div>\n'
        doc = Document((HtmlBlock(html),))
        for spec in ('gfm', 'gfm-on-github'):
            self.assertEqual(render_html(doc, spec=spec, full_document=False), '')
            self.assertEqual(render_html(doc, spec=spec, full_document=False, allow_raw_html=True),
                             '<div><i>a</i>&lt;ScRiPt>x&lt;/ScRiPt><script-info></div>\n')
        self.assertEqual(github('a <title>x</title>', allow_raw_html=True),
                         '<p>a &lt;title>x&lt;/title></p>')

    def test_gfm_rejects_site_extensions_even_in_cells(self):
        doc = parse_ast('A|B\n-|-\n$x$|~~ok~~', spec='gfm-on-github')
        with self.assertRaisesRegex(UnsupportedNodeError, 'InlineMath'):
            render_html(doc, spec='gfm', full_document=False, unsupported='error')
        with self.assertWarnsRegex(UnsupportedNodeWarning, 'InlineMath'):
            body = render(doc, spec='gfm', full_document=False)
        self.assertIn('<td></td><td><s>ok</s></td>', body)
        doc = parse_ast('A[^a]\n\n[^a]: hidden', spec='gfm-on-github')
        self.assertEqual(render(doc, spec='gfm', full_document=False, unsupported='ignore'),
                         '<p>A</p>')
        with self.assertRaisesRegex(UnsupportedNodeError, 'FootnoteReference'):
            render(doc, spec='gfm', full_document=False, unsupported='error')

    def test_published_gfm_examples(self):
        self.assertEqual(len(CASES), 677)
        for case in CASES:
            with self.subTest(example=case['example']):
                doc = parse_ast(case['markdown'], spec='gfm')
                body = render_html(doc, spec='gfm', full_document=False, allow_raw_html=True,
                                   unsupported='error')
                self.assertEqual(body, render_html(doc, spec='gfm-on-github', full_document=False,
                                                   allow_raw_html=True, unsupported='error'))
                actual = body.replace('<section>', '').replace('</section>', '')
                actual = actual.replace('<wbr>', '\n')
                expected = combined_html(case).replace('<hr />', '<hr>').replace('<br />\n', '<br>')
                expected = re.sub(r'(<img [^>\n]*?) />', r'\1>', expected)
                # Only the strikethrough example uses generated del tags.
                if case['example'] == 491:
                    expected = expected.replace('<del>', '<s>').replace('</del>', '</s>')
                expected = expected.replace('<input checked="" disabled="" type="checkbox">',
                                            '<input type="checkbox" disabled checked>')
                expected = expected.replace('<input disabled="" type="checkbox">',
                                            '<input type="checkbox" disabled>')
                self.assertEqual(compact(actual), compact(expected))


class GitHubRendering(unittest.TestCase):
    def test_footnote_spaces_in_table(self):
        html = github('A|B\n-|-\n[^a\u3000b]|[^a b]\n\n[^a\u3000b]: note\n\n[^a b]: /url')
        self.assertIn('<td><sup><a href="#fn-1">1</a></sup></td>', html)
        self.assertIn('<td><a href="/url">^a b</a></td>', html)
        self.assertIn('<li id="fn-1"><p>note</p></li>', html)

    def test_footnote_numbering_scope_and_order(self):
        source = ('# Title\n\nx[^b] y[^a] z[^B]\n\n## Child\n\nend\n\n'
                  '[^a]: alpha\n[^b]: **beta**\n[^unused]: hidden')
        body = github(source)
        self.assertIn('x<sup><a href="#fn-1">1</a></sup> y<sup><a href="#fn-2">2</a></sup>'
                      ' z<sup><a href="#fn-1">1</a></sup>', body)
        self.assertTrue(body.endswith(
            '</section></section><section class="footnotes"><ol>'
            '<li id="fn-1"><p><strong>beta</strong></p></li>'
            '<li id="fn-2"><p>alpha</p></li></ol></section>'))
        doc = parse_ast(source, spec='gfm-on-github')
        page = render(doc, spec='gfm-on-github', full_document=True)
        self.assertIn('<article>' + body + '</article>', page)
        self.assertEqual(github('[^a]: unused'), '')

    def test_reference_inside_link_label(self):
        source = '[text **bold[^a]**](url)\n\n[^a]: note'
        self.assertIn('<a href="url">text <strong>bold</strong></a>'
                      '<sup><a href="#fn-1">1</a></sup>', github(source))

    def test_note_cycles_and_isolation(self):
        renderer = HtmlRenderer(spec='gfm-on-github')
        doc = parse_ast('a[^a]\n\n[^a]: b[^b]\n[^b]: c[^a]', spec='gfm-on-github')
        expected = renderer.render(doc, full_document=False)
        self.assertEqual(expected.count('<li id='), 2)
        self.assertEqual(expected.count('href="#fn-1"'), 2)
        self.assertIn('<a href="#fn-2">2</a>', expected)
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda d: ''.join(renderer.iter_html(d, full_document=False)),
                                    [doc, Document()] * 8))
        self.assertEqual(results, [expected, ''] * 8)

    def test_manual_missing_and_duplicate_notes(self):
        doc = Document((Paragraph((FootnoteReference('X'), FootnoteReference('<missing>'))),),
                       footnotes=tuple(FootnoteDefinition(label='x',
                                       contents=(Paragraph((Text(text),)),))
                                       for text in ('first', 'last')))
        body = render_html(doc, full_document=False, spec='gfm-on-github')
        self.assertIn('[^&lt;missing&gt;]', body)
        self.assertIn('<p>first</p>', body)
        self.assertNotIn('last', body)

    def test_footnote_lines_and_nested_content(self):
        html = github('A[^ref]\n\n[^ref]: $x$\n\n    ~~content~~', line_numbers=True, pretty=True)
        self.assertIn('<sup data-source-line="1"><a href="#fn-1" data-source-line="1">1</a>', html)
        self.assertIn('<section class="footnotes">\n  <ol>\n    <li id="fn-1" data-source-line="3">',
                      html)
        self.assertIn('<code data-source-line="3">x</code>', html)
        self.assertIn('<s data-source-line="5">content</s>', html)

    def test_math_defaults(self):
        source = r'A $x<&$ B' + '\n\n$$\nx<y\nz & x\n$$\n\n```math\nX\n```'
        self.assertEqual(github(source), '<p>A <code>x&lt;&amp;</code> B</p>'
                         '<pre><code>x&lt;y\nz &amp; x</code></pre><pre><code>X</code></pre>')
        self.assertEqual(github('A $`x`$\n\n$$B$$', line_numbers=True),
                         '<p data-source-line="1">A <code data-source-line="1">x</code></p>'
                         '<pre data-source-line="3"><code data-source-line="3">B</code></pre>')
        self.assertEqual(code_math('<i>', display=False, line=None), '<code>&lt;i&gt;</code>')

    def test_math_injection(self):
        calls = []

        def typeset(text, *, display, line):
            calls.append((text, display, line))
            tag = 'div' if display else 'span'
            return f'<{tag}>{escape(text)}</{tag}>'

        source = '# $x&y$\n\n$$\n' + r'\sqrt{a<b}' + '\n$$'
        doc = parse_ast(source, spec='gfm-on-github', line_numbers=True)
        renderer = HtmlRenderer(spec='gfm-on-github', math_renderer=typeset, line_numbers=True)
        page = ''.join(renderer.iter_html(doc, full_document=True))
        self.assertEqual(calls, [('x&y', False, 1), (r'\sqrt{a<b}', True, 3)])
        self.assertIn('<title>x&amp;y</title>', page)
        self.assertIn('<span>x&amp;y</span>', page)
        self.assertIn(r'<div>\sqrt{a&lt;b}</div>', page)
        calls.clear()
        body = render_html(doc, spec='gfm-on-github', math_renderer=typeset, full_document=False)
        self.assertEqual(body, github(source, math_renderer=typeset))
        self.assertTrue(all(line is None for _, _, line in calls))
        calls.clear()
        render_html(doc, spec='gfm', math_renderer=typeset, full_document=False,
                    unsupported='ignore')
        self.assertEqual(calls, [])

    def test_math_callback_contract(self):
        with self.assertRaises(TypeError):
            HtmlRenderer(math_renderer=None)
        with self.assertRaisesRegex(TypeError, 'math_renderer'):
            github('$x$', math_renderer=lambda *args, **kwargs: 42)

        def failed(*args, **kwargs):
            raise RuntimeError('typesetter')

        with self.assertRaisesRegex(RuntimeError, 'typesetter'):
            github('$$x$$', math_renderer=failed)

    def test_alerts_emoji_and_plain_text(self):
        for kind in ('note', 'tip', 'warning', 'important', 'caution'):
            self.assertEqual(github(f'> [!{kind.upper()}]\n> :smile: :shipit:'),
                             f'<aside class="alert alert-{kind}"><p>😄 :shipit:</p></aside>')
        self.assertEqual(len(EMOJI), 1913)
        self.assertTrue(EMOJI.keys() <= NAMES)
        doc = Document((Paragraph((Emoji('<bad>'),)),))
        self.assertEqual(render(doc, full_document=False, spec='gfm-on-github'),
                         '<p>:&lt;bad&gt;:</p>')
        doc = parse_ast('# ~~A~~ :+1:\n\n![~~a~~ $b$ :smile:](pic)', spec='gfm-on-github')
        page = render(doc, spec='gfm-on-github', full_document=True)
        self.assertIn('<title>A 👍</title>', page)
        self.assertIn('alt="a b 😄"', page)

    def test_cli_profiles(self):
        for spec in ('GFM', 'GFM on GitHub'):
            result = invoke_raw('render', '--fragment', '--parse-spec', spec, '--spec', spec,
                                '--unsupported', 'error', data=b'~~a~~ $x$')
            self.assertEqual((result.returncode, result.stderr), (0, b''))
            expected = b'$x$' if spec == 'GFM' else b'<code>x</code>'
            self.assertEqual(result.stdout, b'<p><s>a</s> ' + expected + b'</p>')
        result = invoke_raw('render', '--full', '--spec', 'gfm-on-github', '--parse-spec',
                            'gfm-on-github', '--pretty', data=b'# $x$\n\nA[^a]\n\n[^a]: text')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'<title>x</title>', result.stdout)
        self.assertIn(b'<section class="footnotes">', result.stdout)
