"""HTML page, source mapping and command-line option contracts."""
from pathlib import Path
import tempfile
import unittest

from mal_markdown import HtmlRenderer, parse_ast, render, render_html
from mal_markdown.nodes import Document, Heading, Paragraph, Text
from .test_cli import invoke_raw


class RenderOptionsTests(unittest.TestCase):
    def test_title_selection(self):
        for source in ['## first\n\n# Actual\n\n## last', 'Actual\n===', '# Actual\n\n> # quote']:
            self.assertIn('<title>Actual</title>', render(source, full_document=True))
        doc = Document((Heading(level=1, contents=(Text('Manual'),)),))
        self.assertIn('<title>Manual</title>', render_html(doc, full_document=True))
        for source in ('', '#', '## minor', '> # quote', '# A\n\n# B', '# A\n\n# A',
                       '# A\n\n#', '# <i></i>'):
            with self.subTest(source=source):
                with self.assertRaisesRegex(ValueError, 'title'):
                    render(source, full_document=True)
                page = render(source, full_document=True, title='x & y')
                self.assertIn('<title>x &amp; y</title>', page)
        for bad in ('', ' \n '):
            with self.assertRaises(ValueError):
                render('# Valid', full_document=True, title=bad)
        with self.assertRaises(TypeError):
            render('# Valid', full_document=True, title=42)

    def test_source_line_mapping(self):
        source = ('\n# Title\n\none\n**two**  \n*three* `x` [a](b) ![i](j)\n\n'
                  '---\n\n> ## Quote\n\n- a\n- b\n\n```py\nx\n```')
        doc = parse_ast(source, line_numbers=True)
        expected = (
            '<section data-source-line="2"><h1 data-source-line="2">Title</h1>'
            '<p data-source-line="4">one<wbr data-source-line="4">'
            '<strong data-source-line="5">two</strong><br data-source-line="5">'
            '<em data-source-line="6">three</em> <code data-source-line="6">x</code> '
            '<a href="b" data-source-line="6">a</a> '
            '<img src="j" alt="i" data-source-line="6"></p>'
            '<hr data-source-line="8"><blockquote data-source-line="10">'
            '<h2 data-source-line="10">Quote</h2></blockquote>'
            '<ul data-source-line="12"><li data-source-line="12">a</li>'
            '<li data-source-line="13">b</li></ul>'
            '<pre data-source-line="15"><code class="language-py" data-source-line="15">'
            'x\n</code></pre></section>'
        )
        self.assertEqual(render(source, line_numbers=True, full_document=False), expected)
        self.assertEqual(render_html(doc, line_numbers=True, full_document=False), expected)
        self.assertNotIn('data-source-line', render_html(doc, full_document=False))
        page = render(doc, full_document=True, line_numbers=True)
        self.assertIn('<article data-source-line="1">' + expected + '</article>', page)
        self.assertNotIn('data-source-line', page.split('<article')[0])

    def test_missing_lines_are_not_invented(self):
        renderer = HtmlRenderer(line_numbers=True)
        doc = Document((Paragraph((Text('x', line=5),)), Paragraph((Text('y'),), line=6)))
        self.assertEqual(renderer.render(doc, full_document=False),
                         '<p>x</p><p data-source-line="6">y</p>')
        doc = parse_ast('# Title')
        self.assertNotIn('data-source-line', renderer.render(doc, full_document=True))

    def test_raw_html_removal(self):
        source = '<script>gone()</script>\n\nx <b>text</b> <!-- secret -->`<i>`'
        expected = '<p>x text <code>&lt;i&gt;</code></p>'
        self.assertEqual(render(source, full_document=False), expected)
        self.assertEqual(render(source, full_document=False, pretty=True), expected + '\n')
        self.assertEqual(render('<div>raw</div>', full_document=False), '')
        html = render(source, full_document=False, allow_raw_html=True, line_numbers=True)
        self.assertIn('<script>gone()</script>', html)
        self.assertIn('<b>text</b> <!-- secret -->', html)
        self.assertIn('<code data-source-line="3">&lt;i&gt;</code>', html)

    def test_pretty_blocks(self):
        source = '# A\n\n> 1. *a* **b**\n> 2. c\n\n## B\n\nBody.'
        expected = (
            '<section>\n'
            '  <h1>A</h1>\n'
            '  <blockquote>\n'
            '    <ol>\n'
            '      <li><em>a</em> <strong>b</strong></li>\n'
            '      <li>c</li>\n'
            '    </ol>\n'
            '  </blockquote>\n'
            '  <section>\n'
            '    <h2>B</h2>\n'
            '    <p>Body.</p>\n'
            '  </section>\n'
            '</section>\n'
        )
        self.assertEqual(render(source, full_document=False, pretty=True), expected)
        self.assertEqual(render(source, full_document=False),
                         ''.join(line.lstrip() for line in expected.splitlines()))
        page = render(source, full_document=True, pretty=True)
        self.assertIn('\n  <head>\n    <meta charset="utf-8">\n', page)
        self.assertIn('\n  <body>\n    <article>\n      <section>\n        <h1>A</h1>', page)
        self.assertTrue(page.endswith('    </article>\n  </body>\n</html>\n'))
        self.assertEqual(render('', full_document=False, pretty=True), '')

    def test_pretty_preserves_whitespace(self):
        source = ('# Title\n\nbefore  *a*`b`\nnext  \nlast\n\n'
                  '```\n a\n  b & <x>\n\n```\n\n<pre>\n  exact\n</pre>')
        for pretty in (True, False):
            renderer = HtmlRenderer(pretty=pretty, allow_raw_html=True)
            doc = parse_ast(source)
            page = renderer.render(doc, full_document=True)
            self.assertIn('before  <em>a</em><code>b</code><wbr>next<br>last', page)
            self.assertIn('<pre><code> a\n  b &amp; &lt;x&gt;\n\n</code></pre>', page)
            self.assertIn('<pre>\n  exact\n</pre>', page)
            self.assertEqual(''.join(renderer.iter_html(doc, full_document=True)), page)


class RenderOptionsCliTests(unittest.TestCase):
    def test_filename_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            for name, expected in [('a.b & c.md', 'a.b &amp; c'), ('abc.txt', 'abc.txt')]:
                path = Path(directory) / name
                path.write_text('# A\n\n# B', encoding='utf-8')
                result = invoke_raw('render', '--full', path)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f'<title>{expected}</title>', result.stdout.decode())
                path.write_text('# Heading', encoding='utf-8')
                self.assertIn(b'<title>Heading</title>', invoke_raw('render', '--full', path).stdout)
                result = invoke_raw('render', '--full', path, '--title', 'Override')
                self.assertIn(b'<title>Override</title>', result.stdout)

    def test_stdin_title(self):
        for args in ((), ('-',)):
            result = invoke_raw('render', '--full', *args, data=b'## only')
            self.assertEqual(result.returncode, 2)
            self.assertIn(b'--title', result.stderr)
            self.assertEqual(result.stdout, b'')
        result = invoke_raw('render', '--full', '--title', 'Page', data=b'')
        self.assertIn(b'<title>Page</title>', result.stdout)
        result = invoke_raw('render', '--full', data=b'# Heading')
        self.assertIn(b'<title>Heading</title>', result.stdout)

    def test_unsupported_diagnostics_and_output(self):
        args = ('render', '--fragment', '--parse-spec', 'gfm')
        source = b'keep\n\n~~hidden~~\n\na|b\n-|-\n1|2'
        result = invoke_raw(*args, data=source)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'<p>keep</p><p></p>')
        self.assertIn(b'warning:', result.stderr)
        self.assertIn(b'Strikethrough at line 3', result.stderr)
        self.assertIn(b'Table at line 5', result.stderr)
        quiet = invoke_raw(*args, '--unsupported', 'ignore', data=source)
        self.assertEqual((quiet.stdout, quiet.stderr), (result.stdout, b''))
        strict = invoke_raw(*args, '--unsupported', 'error', data=source)
        self.assertEqual((strict.returncode, strict.stdout), (1, b''))
        self.assertIn(b'Strikethrough', strict.stderr)
        self.assertNotIn(b'Traceback', strict.stderr)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'page.html'
            path.write_bytes(b'old')
            strict = invoke_raw(*args, '--unsupported', 'error', '-o', path, data=source)
            self.assertEqual(strict.returncode, 1)
            self.assertEqual(path.read_bytes(), b'old')
        self.assertEqual(invoke_raw(*args, '--unsupported', 'bad', data=source).returncode, 2)

    def test_cli_combines_options(self):
        source = '# Example\n\nHi <b>raw</b>'
        args = ('render', '--full', '--pretty', '--line-numbers')
        for allow in (False, True):
            flags = ('--allow-raw-html',) if allow else ()
            result = invoke_raw(*args, *flags, data=source.encode())
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = render(source, full_document=True, pretty=True, line_numbers=True,
                              allow_raw_html=allow)
            self.assertEqual(result.stdout.decode(), expected)
