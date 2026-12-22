"""Serializer/API contracts not expressible by the official expected HTML."""
import json
import unittest
from pathlib import Path

from mal_markdown import JsonSerializer, parse, parse_json
from mal_markdown.nodes import (
    LinkDefinition, Alert, Emoji, FootnoteDefinition, FootnoteReference, InlineMath, MathBlock,
    BlockQuote, CodeBlock, CodeSpan, Document, Emphasis, HardBreak, Heading,
    HtmlBlock, HtmlInline, Image, Link, ListBlock, ListItem, Paragraph,
    Section, SoftBreak, SourceSpan, StrongEmphasis, Text, ThematicBreak,
    Strikethrough, Table, TableCell, TableRow, GitHubYamlFrontMatter,
)
from tests.conformance.test_stage2_blocks import CASES

ROOT = Path(__file__).resolve().parents[2]


class JsonApiTests(unittest.TestCase):
    def test_all_node_types_against_fixture(self):
        document = Document((
            Section(level=1, heading=(Text('日本語'),), source=SourceSpan(0, 5),
                    contents=(
                        Paragraph((
                            Text('Example '),
                            Emphasis((StrongEmphasis((Text('nested'),)),)),
                            CodeSpan('x'), SoftBreak(),
                            Link(destination='/path', title='', contents=(Text('link'),)),
                            Image(destination='img.png', contents=(Text('alt'),)),
                            HardBreak(), HtmlInline('<br>'),
                        )),
                        ThematicBreak(),
                        BlockQuote((
                            Heading(level=2, contents=(Text('Quote'),)),
                            ListBlock(ordered=True, start=0, tight=False, contents=(
                                ListItem((Paragraph((Text('item'),)),)), ListItem(),
                            )),
                        )),
                        ListBlock(ordered=False, tight=True, contents=(ListItem(),)),
                        CodeBlock('print(1)\n', info='python'), CodeBlock('x\n'),
                        HtmlBlock('<div>raw</div>\n'),
                        Table(alignments=('left',), contents=(
                            TableRow((TableCell((Strikethrough((Text('old'),)),)),)),
                        )),
                        Alert(kind='note', contents=(Paragraph((
                            Emoji('shipit'), InlineMath('x'), FootnoteReference('a'),
                        )),)),
                        Section(level=2, heading=(StrongEmphasis((Text('Subsection'),)),)),
                    )),
        ), footnotes=(FootnoteDefinition(label='a', contents=(MathBlock('y'),)),),
            front_matter=GitHubYamlFrontMatter('title: 日本語\n', {'title': '日本語'}),
            link_definitions=(LinkDefinition('example', '/demo', 'Demo'),))
        fixture = json.loads((ROOT / 'tests/fixtures/ast_example.json').read_text(encoding='utf-8'))
        serializer = JsonSerializer()
        self.assertEqual(serializer.to_dict(document), fixture)
        self.assertEqual(json.loads(serializer.to_json(document)), fixture)

    def test_empty_document(self):
        self.assertEqual(JsonSerializer().to_dict(Document()), {'type': 'root', 'contents': []})
        self.assertEqual(parse(''), {'type': 'root', 'contents': []})
        self.assertEqual(parse_json(''), '{"type":"root","contents":[]}')

    def test_optional_empty_strings_and_empty_children(self):
        document = Document((CodeBlock('', info=''), Paragraph((Link(destination='', title=''), Image(destination='')))))
        self.assertEqual(JsonSerializer().to_dict(document), {'type': 'root', 'contents': [
            {'type': 'code_block', 'text': '', 'info': ''},
            {'type': 'paragraph', 'contents': [
                {'type': 'link', 'contents': [], 'destination': '', 'title': ''},
                {'type': 'image', 'contents': [], 'destination': ''},
            ]},
        ]})

    def test_json_format_and_unicode(self):
        # Use the official Unicode destination example, not a new syntax case.
        source = next(c['markdown'] for c in CASES if c['example'] == 32)
        compact = parse_json(source)
        pretty = parse_json(source, indent=2)
        self.assertIn('föö', compact)
        self.assertNotIn('\n', compact)
        self.assertIn('\n  "contents"', pretty)
        self.assertFalse(pretty.endswith('\n'))
        self.assertEqual(json.loads(compact), json.loads(pretty))
        self.assertEqual(json.loads(parse_json(source, indent=0)), parse(source))

    def test_fresh_mutable_dictionaries(self):
        doc = Document((Paragraph((Text('original'),)),))
        serializer = JsonSerializer()
        result = serializer.to_dict(doc)
        result['contents'][0]['contents'][0]['text'] = 'changed'
        self.assertEqual(serializer.to_dict(doc)['contents'][0]['contents'][0]['text'], 'original')

    def test_invalid_arguments(self):
        serializer = JsonSerializer()
        with self.assertRaises(TypeError):
            serializer.to_dict(Paragraph())
        for value in (False, '2', 2.5):
            with self.subTest(value=value), self.assertRaises(TypeError):
                parse_json('', indent=value)
        with self.assertRaises(ValueError):
            parse_json('', indent=-1)
