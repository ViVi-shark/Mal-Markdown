"""Public HTML renderer contracts, including project-specific HTML choices."""
from concurrent.futures import ThreadPoolExecutor
import re
import sys
import tempfile
from pathlib import Path
import unittest
import warnings

from mal_markdown import (
    HtmlRenderer, MarkdownSpec, RenderSpec, UnsupportedNodeError, UnsupportedNodeWarning,
    UnsupportedPolicy, parse_ast, render, render_html,
)
from mal_markdown.nodes import (
    BlockQuote, Document, Emphasis, FootnoteDefinition, Heading,
    HtmlBlock, Image, Link, Paragraph, Section, Text,
)
from tests.conformance.test_stage2_blocks import CASES
from .test_cli import invoke_raw


class RenderTests(unittest.TestCase):
    def test_required_full_document(self):
        for fn in (render, render_html, HtmlRenderer().render, HtmlRenderer().iter_html):
            with self.assertRaises(TypeError):
                fn(Document())
            for bad in (None, 1, 'false'):
                with self.assertRaises(TypeError):
                    fn(Document(), full_document=bad)
        with self.assertRaises(ValueError):
            render('', full_document=False, title='ignored')
        with self.assertRaises(TypeError):
            render_html({}, full_document=False)
        with self.assertRaises(TypeError):
            HtmlRenderer(allow_raw_html=1)

    def test_profile_selection(self):
        self.assertEqual(list(RenderSpec), ['commonmark', 'gfm', 'gfm-on-github', 'vfm'])
        for spec in ('CommonMark', RenderSpec.COMMONMARK, MarkdownSpec.COMMONMARK):
            self.assertEqual(render('hello', spec=spec, full_document=False), '<p>hello</p>')
        for bad in ('github', 'markdown', ''):
            with self.assertRaises(ValueError):
                render('x', spec=bad, full_document=False)
        with self.assertRaises(TypeError):
            HtmlRenderer(spec=None)
        with self.assertRaises(ValueError):
            render(Document(), parse_spec='gfm', full_document=False)
        self.assertEqual(render('~~abc~~', full_document=False), '<p>~~abc~~</p>')
        with self.assertWarnsRegex(UnsupportedNodeWarning, 'Strikethrough'):
            self.assertEqual(render('~~abc~~', full_document=False, parse_spec='gfm'), '<p></p>')

    def test_empty_and_document_wrapper(self):
        self.assertEqual(render('', full_document=False), '')
        empty = render('', full_document=True, title='Empty')
        self.assertTrue(empty.startswith('<!DOCTYPE html><html><head>'))
        self.assertIn('<meta charset="utf-8">', empty)
        self.assertIn('<title>Empty</title>', empty)
        suffix = '</head><body><article></article></body></html>'
        self.assertTrue(empty.endswith(suffix))
        doc = parse_ast('# A *B* & `C` ![alt](image)\n\nHi')
        full = render_html(doc, full_document=True)
        self.assertIn('<title>A B &amp; C alt</title>', full)
        self.assertIn('<article>' + render_html(doc, full_document=False) + '</article>', full)
        explicit = render(doc, full_document=True, title='</title><x> & "')
        self.assertIn('<title>&lt;/title&gt;&lt;x&gt; &amp; &quot;</title>', explicit)

    def test_nested_sections_and_headings(self):
        src = 'intro\n\n# *First*\n\n### Sub\n\n> ## Quote\n\n# Last'
        want = ('<p>intro</p>\n<section>\n<h1><em>First</em></h1>\n'
                '<section>\n<h3>Sub</h3>\n<blockquote>\n<h2>Quote</h2>\n</blockquote>\n'
                '</section>\n</section>\n<section>\n<h1>Last</h1>\n</section>\n')
        self.assertEqual(render(src, full_document=False), want.replace('\n', ''))
        for level in range(1, 7):
            doc = Document((Heading(level=level),))
            self.assertEqual(render(doc, full_document=False), f'<h{level}></h{level}>')

    def test_breaks_and_inline(self):
        source = 'abc\nxyz  \n**b** *i* `x<&`\n\n---'
        want = ('<p>abc<wbr>xyz<br><strong>b</strong> <em>i</em> '
                '<code>x&lt;&amp;</code></p><hr>')
        doc = parse_ast(source, spec='gfm', line_numbers=True)
        self.assertEqual(render_html(doc, full_document=False), want)
        self.assertEqual(''.join(HtmlRenderer().iter_html(doc, full_document=False)), want)

    def test_lists(self):
        self.assertEqual(render('3. x\n4. y', full_document=False),
                         '<ol start="3"><li>x</li><li>y</li></ol>')
        self.assertEqual(render('- a\n\n- b', full_document=False),
                         '<ul><li><p>a</p></li><li><p>b</p></li></ul>')
        with self.assertWarnsRegex(UnsupportedNodeWarning, 'ListItem.checked'):
            task = render('- [x] yes\n- [ ] no', full_document=False, parse_spec='gfm')
        self.assertEqual(task, '<ul><li>yes</li><li>no</li></ul>')

    def test_code_and_raw_html(self):
        code = '```py"test other\n<script>&\n```'
        self.assertEqual(render(code, full_document=False),
                         '<pre><code class="language-py&quot;test">'
                         '&lt;script&gt;&amp;\n</code></pre>')
        source = '<div>raw</div>\n\n*X* <b>bold</b>'
        self.assertEqual(render(source, full_document=False),
                         '<p><em>X</em> bold</p>')
        self.assertEqual(render(source, full_document=False, allow_raw_html=True),
                         '<div>raw</div>\n<p><em>X</em> <b>bold</b></p>')
        filtered = Document((HtmlBlock('<script>x</script>', tagfilter=True),))
        self.assertNotIn('<script>', render(filtered, full_document=False, allow_raw_html=True))

    def test_links_and_images(self):
        doc = Document((Paragraph((
            Link(destination='/道?a=1&b=2', title='"<t>"', contents=(Text('A & B'),)),
            Image(destination='img x', title='', contents=(Text('"<'), Emphasis((Text('a'),)),
                  Image(destination='ignored', contents=(Text('nested'),)))),
        )),))
        self.assertEqual(render_html(doc, full_document=False),
                         '<p><a href="/%E9%81%93?a=1&amp;b=2" title="&quot;&lt;t&gt;&quot;">'
                         'A &amp; B</a><img src="img%20x" alt="&quot;&lt;anested" title=""></p>')
        self.assertEqual(render('[x][id]\n\n[id]: /u', full_document=False),
                         '<p><a href="/u">x</a></p>')
        self.assertEqual(render('[id]: /u', full_document=False), '')
        for dst in ('JavaScript:foo', 'java\nscript:foo', 'data:text/plain,x', 'file:///tmp'):
            doc = Document((Paragraph((Link(destination=dst), Image(destination=dst))),))
            self.assertEqual(render_html(doc, full_document=False),
                             '<p><a href=""></a><img src="" alt=""></p>')

    def test_unsupported_subtrees(self):
        source = 'before ~~hidden~~ end\n\na|b\n-|-\n~~x~~|y\n\nafter'
        doc = parse_ast(source, spec='gfm', line_numbers=True)
        want = '<p>before  end</p><p>after</p>'
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter('always')
            self.assertEqual(render_html(doc, full_document=False), want)
        self.assertEqual(len(notices), 2)
        self.assertIn('Strikethrough at line 1', str(notices[0].message))
        self.assertIn('Table at line 3', str(notices[1].message))
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            self.assertEqual(render(doc, full_document=False, unsupported='ignore'), want)
        with self.assertRaises(UnsupportedNodeError) as error:
            HtmlRenderer(unsupported=UnsupportedPolicy.ERROR).iter_html(doc, full_document=False)
        self.assertIs(error.exception.node, doc.contents[0].contents[1])
        with self.assertRaisesRegex(UnsupportedNodeError, 'Table'):
            render('a|b\n-|-', parse_spec='gfm', full_document=False, unsupported='error')

    def test_extension_nodes(self):
        source = ('> [!NOTE]\n> :heart: $hidden$\n\n:heart: $x$ [^n]\n\n$$x&y$$\n\n'
                  '[^n]: **note**\n\n[^unused]: hidden')
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter('always')
            body = render(source, parse_spec='gfm-on-github', full_document=False)
        self.assertEqual(body, '<p>  </p>')
        self.assertEqual([str(n.message).split()[-1] for n in notices],
                         ['Alert', 'Emoji', 'InlineMath', 'FootnoteReference', 'MathBlock',
                          'FootnoteDefinition', 'FootnoteDefinition'])
        doc = Document(footnotes=(FootnoteDefinition(label='unused'),))
        with self.assertRaisesRegex(UnsupportedNodeError, 'FootnoteDefinition'):
            render(doc, full_document=False, unsupported='error')

    def test_unsupported_in_plain_text(self):
        doc = parse_ast('# First ~~last~~\n\n![a~~b~~](pic)', spec='gfm')
        page = render(doc, full_document=True, unsupported='ignore')
        self.assertIn('<title>First</title>', page)
        self.assertIn('<img src="pic" alt="a">', page)
        with self.assertRaisesRegex(UnsupportedNodeError, 'Strikethrough'):
            render('![~~hidden~~](x)', parse_spec='gfm', full_document=False,
                   unsupported='error')

    def test_options_and_session_isolation(self):
        for name in ('allow_raw_html', 'line_numbers', 'pretty', 'unsupported'):
            with self.assertRaises(TypeError):
                HtmlRenderer(**{name: 1})
        with self.assertRaises(ValueError):
            HtmlRenderer(unsupported='pass')
        renderer = HtmlRenderer(line_numbers=True, pretty=True)
        docs = [parse_ast('# One', line_numbers=True), parse_ast('# Two')] * 10
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda d: renderer.render(d, full_document=True), docs))
        self.assertEqual(results, results[:2] * 10)
        self.assertIn('data-source-line', results[0])
        self.assertNotIn('data-source-line', results[1])

    def test_deep_render(self):
        depth = 2500
        limit = sys.getrecursionlimit()
        block = Paragraph((Text('x'),))
        inline = Text('a')
        for _ in range(depth):
            block = BlockQuote((block,))
            inline = Emphasis((inline,))
        title = Section(level=1, heading=(inline,), contents=(block,))
        html = render(Document((title,)), full_document=True)
        self.assertEqual(html.count('<blockquote>'), depth)
        self.assertEqual(html.count('</em>'), depth)
        self.assertIn('<title>a</title>', html)
        self.assertEqual(sys.getrecursionlimit(), limit)

    def test_published_examples_with_documented_output_differences(self):
        self.assertEqual(len(CASES), 655)
        for case in CASES:
            with self.subTest(example=case['example']):
                doc = parse_ast(case['markdown'])
                body = render_html(doc, full_document=False, allow_raw_html=True)
                actual = body.replace('<section>', '').replace('</section>', '')
                actual = actual.replace('<wbr>', '\n')
                expected = case['html'].replace('<hr />', '<hr>').replace('<br />\n', '<br>')
                expected = re.sub(r'(<img [^>\n]*?) />', r'\1>', expected)
                # Normalize only whitespace at block boundaries in both outputs.
                def compact(value):
                    value = re.sub(r'(</?(?:blockquote|ul|ol|li|h[1-6]|hr)>|</(?:p|pre)>'
                                   r'|<ol start="\d+">)\n', r'\1', value)
                    return re.sub(r'\n(?=<(?:blockquote|[ou]l|pre|hr|h[1-6])\b)', '', value)
                self.assertEqual(compact(actual), compact(expected))
                page = render_html(doc, full_document=True, title='Test', allow_raw_html=True)
                self.assertIn('<article>' + body + '</article>', page)


class RenderCliTests(unittest.TestCase):
    def test_modes_required_and_exclusive(self):
        for opts in [(), ('--full', '--fragment'), ('--fragment', '--title', 'bad'),
                     ('--fragment', '--spec', 'github'), ('--fragment', '--spec', 'other')]:
            result = invoke_raw('render', *opts, data=b'x')
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(result.stdout)

    def test_stdin_and_file(self):
        source = '# 日本語\n\n~~hello~~'
        result = invoke_raw('render', '--fragment', '--spec', 'CommonMark', '--parse-spec', 'gfm',
                            data=source.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = render(source, full_document=False, parse_spec='gfm', unsupported='ignore')
        self.assertEqual(result.stdout.decode(), expected)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'a.md'
            out = Path(folder) / 'a.html'
            path.write_text(source, encoding='utf-8')
            result = invoke_raw('render', '--full', '--title', 'test & title', path, '-o', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(result.stdout)
            html = out.read_bytes()
            page = render(source, full_document=True, title='test & title')
            self.assertEqual(html.decode(), page)
            self.assertEqual(invoke_raw('render', '--full', '-o', out, data=b'\xff').returncode, 1)
            self.assertEqual(out.read_bytes(), html)
