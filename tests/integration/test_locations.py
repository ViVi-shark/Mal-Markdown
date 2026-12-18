"""Root, document definitions and original source line contracts."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
import io
import json
import unittest

from mal_markdown import (
    MarkdownParser, MarkdownSpec, JsonSerializer, parse_ast, parse_blocks, parse_inlines,
    parse, parse_json, dump_json,
)
from mal_markdown.nodes import (
    Document, FootnoteDefinition, FootnoteReference, LinkDefinition, Node, Paragraph,
    Section, Text,
)
from mal_markdown.parser import ParseContext
from .test_cli import invoke


GITHUB = MarkdownSpec.GFM_ON_GITHUB


def walk(node):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for field in ('link_definitions', 'footnotes', 'contents', 'heading'):
            stack.extend(reversed(getattr(current, field, ())))


class RootTests(unittest.TestCase):
    def test_root_and_empty(self):
        doc = parse_ast('')
        self.assertIsInstance(doc, Node)
        self.assertEqual(doc.type, 'root')
        self.assertEqual((doc.contents, doc.footnotes, doc.link_definitions), ((), (), ()))
        self.assertEqual(parse(''), {'type': 'root', 'contents': []})
        self.assertEqual(parse('', line_numbers=True), {'type': 'root', 'line': 1, 'contents': []})

    def test_position_independent_definitions(self):
        body = '# Part\n\nA[^n] [text][id]\n\n## Next'
        definitions = '[^n]: **note** [id]\n\n[id]: /url "title"'
        before = parse_ast(definitions + '\n\n' + body, spec=GITHUB)
        after = parse_ast(body + '\n\n' + definitions, spec=GITHUB)
        self.assertEqual(before, after)
        self.assertEqual(len(after.contents), 1)
        self.assertEqual(len(after.contents[0].contents), 2)
        self.assertEqual(after.footnotes[0].contents[0].contents[-1].destination, '/url')
        self.assertEqual(after.link_definitions, (LinkDefinition('id', '/url', 'title'),))
        self.assertEqual(after.contents[0].contents[0].contents[1], FootnoteReference('n'))

    def test_nested_definitions_and_source_order(self):
        s = ('# A\n\n> body [ref]\n>\n> [^n]: nested\n\n- item\n\n  [ref]: /one\n'
             '\n[^b]: other\n\n[REF]: /two\n[unused]: /third')
        doc = parse_ast(s, spec=GITHUB, line_numbers=True)
        self.assertEqual([(n.label,n.line) for n in doc.footnotes], [('n', 5), ('b', 11)])
        self.assertEqual([(n.label,n.line) for n in doc.link_definitions],
                         [('ref', 9), ('REF', 13), ('unused', 14)])
        self.assertEqual(doc.contents[0].contents[0].contents[0].contents[-1].destination, '/one')
        for block in doc.contents:
            self.assertFalse(any(isinstance(n, (FootnoteDefinition, LinkDefinition))
                                 for n in walk(block)))

    def test_links_keep_resolution_and_original_label(self):
        source = ('\n[First Label]:\n  /a&amp;b\n  "one &amp; two"\n'
                  '[x]: /img\n[link][first label] ![alt][x] [inline](/i)')
        for spec in MarkdownSpec:
            doc = parse_ast(source, spec=spec, line_numbers=True)
            a, b = doc.link_definitions
            self.assertEqual(a, LinkDefinition('First Label', '/a&b', 'one & two'))
            self.assertEqual((a.line, b.line, doc.contents[0].line), (2, 5, 6))
            self.assertEqual(source[a.source.start:a.source.end], source[1:source.index('[x]')])
            self.assertEqual([n.destination for n in doc.contents[0].contents[::2]],
                             ['/a&b', '/img', '/i'])
        self.assertEqual(parse('[abc]: /only')['contents'], [])
        self.assertNotIn('link_definitions', parse('`[id]: /code`\n\n[link](/direct)'))

    def test_footnote_definition_keeps_its_own_lines(self):
        doc = parse_ast('text[^n]\n\n[^n]: first  \nsecond\n\n    # Local\n\n    more',
                        spec=GITHUB, line_numbers=True)
        note, = doc.footnotes
        self.assertEqual((note.line, note.contents[0].line), (3, 3))
        self.assertEqual([n.line for n in note.contents[0].contents], [3, 3, 4])
        self.assertEqual([(b.type, b.line) for b in note.contents[1:]],
                         [('heading', 6), ('paragraph', 8)])
        self.assertEqual(doc.contents[0].contents[-1].line, 1)

    def test_root_shape_validation_and_copying(self):
        notes = [FootnoteDefinition(label='n')]
        links = [LinkDefinition('a', '/a')]
        doc = Document(footnotes=notes, link_definitions=links)
        notes.clear()
        links.clear()
        data = JsonSerializer().to_dict(doc)
        data['footnotes'].clear()
        self.assertEqual(len(doc.footnotes), 1)
        self.assertEqual(len(doc.link_definitions), 1)
        for bad in (doc, doc.footnotes[0], doc.link_definitions[0]):
            with self.assertRaises(TypeError):
                Document((bad,))
            with self.assertRaises(TypeError):
                Section(level=1, contents=(bad,))
        with self.assertRaises(TypeError):
            Document(footnotes=(Paragraph(),))
        with self.assertRaises(FrozenInstanceError):
            doc.line = 3


class LineTests(unittest.TestCase):
    def test_multiline_offsets_and_normalization(self):
        s = '\n# A\n\n> hello  \n> **one\ntwo**\n\nNext\nline\n---\n'
        for newline in ('\n','\r\n','\r'):
            doc = parse_ast('\ufeff' + s.replace('\n', newline), line_numbers=True)
            self.assertEqual([(n.type, n.line) for n in walk(doc)], [
                ('root',1), ('section',2), ('text',2), ('block_quote',4), ('paragraph',4),
                ('text',4), ('hard_break',4), ('strong_emphasis',5), ('text',5),
                ('soft_break',5), ('text',6), ('section',8), ('text',8),
                ('soft_break',8), ('text',9),
            ])

    def test_inline_cursor_uses_physical_lines(self):
        nodes = parse_inlines('\n\na&#10;b *x* `a\nb` [z](\n /u\n "title"\n) after\n'
                              '![a\nb](img)\n<https://site.test>', line_numbers=True)
        self.assertEqual([(n.type,n.line) for n in nodes], [
            ('text',3), ('emphasis',3), ('text',3), ('code_span',3), ('text',4),
            ('link',4), ('text',7), ('soft_break',7), ('image',8), ('soft_break',9),
            ('link',10),
        ])
        self.assertEqual([n.line for n in nodes[8].contents], [8,8,9])
        self.assertEqual(nodes[-1].contents[0].line, 10)

    def test_gfm_rows_and_tasks(self):
        s = '\n> A|B\n> -|-\n> foo\n> **b**|www.a.test\n\n- [x]\n  next\n- [ ] b'
        quote, listing = parse_ast(s, spec='gfm', line_numbers=True).contents
        table, = quote.contents
        self.assertEqual([row.line for row in table.contents], [2,4,5])
        for row in table.contents:
            self.assertTrue(all(n.line == row.line for n in walk(row)))
        self.assertEqual([n.line for n in listing.contents], [7,9])
        self.assertEqual(listing.contents[0].contents[0].contents[0].line, 8)

    def test_github_nodes_and_multiline_math(self):
        s = '\n> [!NOTE]\n> $a$ :smile:\n\n$$\nx\n$$\n\n```math\ny\n```\n\nend'
        doc = parse_ast(s, spec=GITHUB, line_numbers=True)
        self.assertEqual([(n.type,n.line) for n in walk(doc)], [
            ('root',1), ('alert',2), ('paragraph',3), ('inline_math',3),
            ('text',3), ('emoji',3), ('math_block',5), ('math_block',9),
            ('paragraph',13), ('text',13),
        ])

    def test_cli_and_apis(self):
        source = '\n# Title\n\nbody[^a]\n\n[^a]: [x]\n\n[x]: /url'
        for spec in MarkdownSpec:
            options = dict(spec=spec, line_numbers=True)
            doc = parse_ast(source, **options)
            self.assertTrue(all(n.line is not None for n in walk(doc)))
            self.assertTrue(all(n.line is None for n in walk(parse_ast(source, spec=spec))))
            self.assertNotIn('"line":', parse_json(source, spec=spec))
            expected = parse_json(source, indent=2, **options)
            self.assertEqual(json.loads(expected), parse(source, **options))
            sink = io.StringIO()
            dump_json(source, sink, indent=2, **options)
            self.assertEqual(sink.getvalue(), expected)
            result = invoke('--line-numbers', '--spec', spec, '--pretty', data=source.encode())
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.decode(), expected + '\n')

    def test_reuse_and_context(self):
        parser = MarkdownParser(line_numbers=True)
        flags = [True,False] * 15
        with ThreadPoolExecutor(4) as pool:
            values = list(pool.map(lambda flag: parser.parse('\na', line_numbers=flag), flags))
        self.assertEqual([doc.contents[0].line for doc in values],[2,None] * 15)
        self.assertEqual(parser.parse('\n\nb').contents[0].line, 3)
        ctx = ParseContext(spec=GITHUB, line_numbers=True)
        doc = parse_blocks('\ntext\n\n[^n]: test', context=ctx)
        self.assertEqual((doc.line, doc.contents[0].line, doc.footnotes[0].line), (1,2,4))
        with self.assertRaises(ValueError):
            parse_inlines('x', context=ctx, line_numbers=False)
        self.assertEqual(parse_inlines('\n[^n]', context=ctx)[0].line, 2)

    def test_option_and_node_validation(self):
        for bad in (1, 'yes', []):
            for fn in (parse_ast, parse_json, parse, parse_blocks, parse_inlines):
                with self.assertRaises(TypeError):
                    fn('x', line_numbers=bad)
        for bad in (False, 1.0):
            with self.assertRaises(TypeError):
                Text('x', line=bad)
        for bad in (0,-1):
            with self.assertRaises(ValueError):
                Document(line=bad)
        self.assertEqual(Text('a', line=2), Text('a', line=5))

    def test_deep_tree(self):
        doc = parse_ast('\n' + '> ' * 1500 + '**x**', line_numbers=True)
        self.assertEqual(sum(n.line == 2 for n in walk(doc)), 1503)
        self.assertIn('"type":"text","line":2', JsonSerializer().to_json(doc))
