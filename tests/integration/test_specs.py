"""Cross-specification contracts outside the HTML example suite."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import tempfile
import unittest

from mal_markdown import (
    BlockParser, InlineParser, JsonSerializer, MarkdownParser, MarkdownSpec,
    dump_json, parse, parse_ast, parse_blocks, parse_inlines, parse_json,
)
from mal_markdown.nodes import (
    CodeSpan, Document, Heading, HtmlBlock, HtmlInline, Link,
    ListItem, Paragraph, Section, Strikethrough, Table, TableCell, TableRow, Text,
)
from mal_markdown.parser import ParseContext
from mal_markdown.parser.blocks import RawTable
from mal_markdown.parser.gfm.html import filter_html
from tests.integration.test_cli import invoke

SAMPLE = '# ~~Title~~\n\n- [X] done\n- [ ] open\n\nA | B\n:-|--:\nwww.a.com | ~b~'


class SpecTests(unittest.TestCase):
    def test_defaults_and_case(self):
        self.assertEqual(set(MarkdownSpec), {'commonmark', 'gfm', 'gfm-on-github', 'vfm'})
        for fn in (parse, parse_ast, parse_json, parse_blocks, parse_inlines):
            self.assertEqual(fn(SAMPLE), fn(SAMPLE, spec='CommonMark'))
            self.assertEqual(fn(SAMPLE, spec=MarkdownSpec.GFM), fn(SAMPLE, spec='GFM'))
            self.assertNotEqual(fn(SAMPLE), fn(SAMPLE, spec='gfm'))
        self.assertEqual(parse_inlines('~~abc~~'), (Text('~~abc~~'),))

    def test_invalid_spec_before_output(self):
        for fn in (parse, parse_ast, parse_json, parse_blocks, parse_inlines):
            for value in ('github', 'markdown', 'gfm-extra', ''):
                with self.assertRaises(ValueError):
                    fn('', spec=value)
            with self.assertRaises(TypeError):
                fn('', spec=False)
        fp = io.StringIO()
        with self.assertRaises(ValueError):
            dump_json('abc', fp, spec='unknown')
        self.assertEqual(fp.getvalue(), '')

    def test_shared_context_and_overrides(self):
        context = ParseContext(spec='GFM')
        parse_blocks('[key]: /test', context=context)
        self.assertEqual(parse_inlines('~[key]~', context=context),
                         (Strikethrough((Link(destination='/test', contents=(Text('key'),)),)),))
        with self.assertRaises(ValueError):
            parse_blocks('[x]: /other', context=context, spec='commonmark')
        self.assertIsNone(context.references.resolve('x'))
        for cls, fn in ((MarkdownParser, parse_ast), (BlockParser, parse_blocks),
                        (InlineParser, parse_inlines)):
            parser = cls(spec='gfm')
            self.assertEqual(parser.parse(SAMPLE), fn(SAMPLE, spec='gfm'))
            self.assertEqual(parser.parse(SAMPLE, spec='commonmark'), fn(SAMPLE))
            self.assertEqual(parser.parse(SAMPLE), fn(SAMPLE, spec='gfm'))

    def test_no_mode_leak_across_threads(self):
        parser = MarkdownParser()
        modes = ['gfm', 'commonmark', 'vfm', 'gfm-on-github'] * 20
        expected = {mode: parse_ast(SAMPLE, spec=mode) for mode in modes}
        with ThreadPoolExecutor(max_workers=4) as pool:
            result = list(pool.map(lambda mode: parser.parse(SAMPLE, spec=mode), modes))
        self.assertEqual(result, [expected[m] for m in modes])

    def test_cli_and_streaming(self):
        for mode in ('GFM', 'commonmark', 'VFM'):
            expected = parse_json(SAMPLE, indent=2, spec=mode)
            result = invoke('--pretty', '--spec', mode, data=SAMPLE.encode())
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, (expected + '\n').encode())
            fp = io.StringIO()
            dump_json(SAMPLE, fp, indent=2, spec=mode)
            self.assertEqual(fp.getvalue(), expected)
            self.assertEqual(json.loads(expected), parse(SAMPLE, spec=mode))
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'a.json'
            out.write_bytes(b'keep')
            result = invoke('--spec', 'other', '-o', out, data=b'# x')
            self.assertEqual(result.returncode, 2)
            self.assertEqual(out.read_bytes(), b'keep')

    def test_sections_and_container_scope(self):
        section, = parse_ast(SAMPLE, spec='gfm').contents
        self.assertIsInstance(section, Section)
        self.assertEqual(section.heading, (Strikethrough((Text('Title'),)),))
        listing, table = section.contents
        self.assertEqual([item.checked for item in listing.contents], [True, False])
        self.assertEqual(listing.contents[0].contents[0], Paragraph((Text('done'),)))
        self.assertEqual(table.alignments, ('left', 'right'))
        self.assertEqual(table.contents[1].contents[0].contents[0].destination, 'http://www.a.com')
        doc = parse_ast('> # ~x~\n>\n> - [x] **done**', spec='gfm')
        self.assertIsInstance(doc.contents[0].contents[0], Heading)
        self.assertTrue(doc.contents[0].contents[1].contents[0].checked)

    def test_tasks_only_first_paragraph_and_no_github_extras(self):
        source = '1. [x]yes\n2. ordinary\n\n   [x] later\n3. [ ] \n4. [X]\tgood'
        items = parse_ast(source, spec='gfm').contents[0].contents
        self.assertEqual([i.checked for i in items], [None, None, False, True])
        for text in ('[^note]', '@user #123', ':heart:', '==mark==', '$x$', 'ftp://a.test'):
            self.assertEqual(parse_inlines(text, spec='gfm'), (Text(text),))
        for text in ('> [!NOTE]\n> Details', '[^a]\n\n[^a]: /ordinary', '~~~mermaid\nx\n~~~'):
            self.assertEqual(parse(text, spec='gfm'), parse(text))

    def test_table_refs_escaped_pipes_and_shape(self):
        source = ('> A | [r]\n> :- | :-:\n> \x60a\\|b\x60 | ~~old~~ | extra\n> x\n\n[r]: /go')
        raw = parse_blocks(source, spec='gfm').contents[0].contents[0]
        self.assertIsInstance(raw, RawTable)
        self.assertEqual(raw.rows[-1], ('x', ''))
        table = parse_ast(source, spec='gfm').contents[0].contents[0]
        self.assertEqual(table.contents[0].contents[1].contents[0].destination, '/go')
        self.assertEqual(table.contents[1].contents[0].contents, (CodeSpan('a|b'),))
        self.assertEqual(table.contents[2].contents[1].contents, ())
        self.assertEqual(table.source, raw.source)
        body = parse_ast('intro\nA|B\n-|-\nx|y\n# end', spec='gfm').contents
        self.assertEqual(tuple(n.type for n in body), ('paragraph', 'table', 'section'))

    def test_strike_delimiters_and_link_precedence(self):
        for literal in ('~a~~', '~~x~', '~~~no~~~', '\\~x~', '~ x ~'):
            self.assertEqual(parse_inlines(literal, spec='gfm'), (Text(literal.lstrip('\\')),))
        link, = parse_inlines('[go www.site.test](/url)', spec='gfm')
        self.assertEqual(link.destination, '/url')
        self.assertEqual(link.contents, (Text('go www.site.test'),))
        self.assertEqual(parse_inlines('\x60~~code~~\x60', spec='gfm'), (CodeSpan('~~code~~'),))

    def test_extended_autolinks(self):
        text = ('www.a.b! https://foo.bar/a(b)) ftp://foo.bar www.x_y.org '
                'http://foo_bar.x.y/z user@x.y xmpp:user@x.y/abc@x.dev/path')
        links = [n.destination for n in parse_inlines(text, spec='GFM') if isinstance(n, Link)]
        self.assertEqual(links, ['http://www.a.b', 'https://foo.bar/a(b)',
                                 'http://foo_bar.x.y/z', 'mailto:user@x.y',
                                 'xmpp:user@x.y/abc@x.dev'])

    def test_tagfilter_preserves_raw_html(self):
        for name in ('title', 'textarea', 'style', 'xmp', 'iframe', 'noembed',
                     'noframes', 'script', 'plaintext'):
            raw = f'<{name.upper()} a="b"></{name}>'
            inline = parse_inlines(raw, spec='gfm')
            self.assertEqual(''.join(n.text for n in inline), raw)
            self.assertTrue(all(isinstance(n, HtmlInline) and n.tagfilter for n in inline))
            self.assertEqual(filter_html(raw), raw.replace('<', '&lt;'))
            self.assertTrue(all(n.tagfilter is None for n in parse_inlines(raw)))
        self.assertEqual(filter_html('<script-info>'), '<script-info>')
        block, = parse_ast('<script>x</script>', spec='gfm').contents
        self.assertIsInstance(block, HtmlBlock)
        self.assertTrue(block.tagfilter)
        self.assertTrue(parse('<script>x</script>', spec='gfm')['contents'][0]['tagfilter'])

    def test_manual_ast_and_validation(self):
        rows = [TableRow((TableCell((Text('a'),)),))]
        align = ['none']
        table = Table(alignments=align, contents=rows)
        rows.clear()
        align.clear()
        with self.assertRaises(ValueError):
            Table(alignments=('left', 'right'), contents=table.contents)
        with self.assertRaises(ValueError):
            Table(alignments=('top',), contents=table.contents)
        with self.assertRaises(TypeError):
            ListItem((Paragraph(),), checked=1)
        with self.assertRaises(TypeError):
            Document((TableCell(),))
        result = JsonSerializer().to_dict(Document((table,)))
        result['contents'][0]['alignments'].clear()
        self.assertEqual(table.alignments, ('none',))

    def test_shared_grammar_same_output(self):
        text = '# Title\n\n- **bold** [a][id]\n\n> \x60x\x60\n\n[id]: /url'
        self.assertEqual(parse_json(text), parse_json(text, spec='gfm'))
        self.assertEqual(parse_ast(text), parse_ast(text, spec='GFM'))
