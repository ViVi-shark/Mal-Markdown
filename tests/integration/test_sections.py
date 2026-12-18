"""Document outline invariants independent of the CommonMark HTML fixture."""
import io
import json
import sys
import unittest
from dataclasses import FrozenInstanceError

from mal_markdown import Section, parse_ast, parse_blocks
from mal_markdown.nodes import (
    BlockQuote, CodeBlock, Document, Heading, Link, LinkDefinition, ListBlock, ListItem,
    Paragraph, SourceSpan, StrongEmphasis, Text,
)
from mal_markdown.parser.blocks import RawHeading


class SectionTests(unittest.TestCase):
    def test_outline_nesting_and_preamble(self):
        source = 'Preamble\n\n# A\n\nBody\n\n### C\n\n## B\n\n### D\n\n# E'
        document = parse_ast(source)
        expected = Document((
            Paragraph((Text('Preamble'),)),
            Section(level=1, heading=(Text('A'),), contents=(
                Paragraph((Text('Body'),)),
                Section(level=3, heading=(Text('C'),)),
                Section(level=2, heading=(Text('B'),), contents=(
                    Section(level=3, heading=(Text('D'),)),
                )),
            )),
            Section(level=1, heading=(Text('E'),)),
        ))
        self.assertEqual(document, expected)

    def test_initial_deep_level_same_level_and_empty_heading(self):
        self.assertEqual(parse_ast('### A\n### B\n##\n# C'), Document((
            Section(level=3, heading=(Text('A'),)),
            Section(level=3, heading=(Text('B'),)),
            Section(level=2),
            Section(level=1, heading=(Text('C'),)),
        )))

    def test_no_heading_no_section(self):
        self.assertEqual(parse_ast('Just text'), Document((Paragraph((Text('Just text'),)),)))
        self.assertEqual(parse_ast(''), Document())
        self.assertEqual(parse_ast('> # Quote'), Document((
            BlockQuote((Heading(level=1, contents=(Text('Quote'),)),)),
        )))

    def test_atx_setext_and_reference_resolution(self):
        doc = parse_ast('# **Bold** [ref]\n\nTitle\n-----\n\n[ref]: /u')
        self.assertEqual(doc, Document((Section(
            level=1, heading=(StrongEmphasis((Text('Bold'),)), Text(' '),
                              Link(destination='/u', contents=(Text('ref'),))),
            contents=(Section(level=2, heading=(Text('Title'),)),),
        ),), link_definitions=(LinkDefinition('ref', '/u'),)))
        self.assertIsInstance(parse_blocks('# A').contents[0], RawHeading)

    def test_container_scope_and_literals(self):
        source = '# Outer\n\n> ## Quote\n\n- ### Item\n\n  Body\n\n~~~\n# Literal\n~~~\n\n## Next'
        section = parse_ast(source).contents[0]
        self.assertIsInstance(section, Section)
        quote, listing, code, child = section.contents
        self.assertIsInstance(quote, BlockQuote)
        self.assertEqual(quote.contents[0], Heading(level=2, contents=(Text('Quote'),)))
        self.assertIsInstance(listing, ListBlock)
        self.assertEqual(listing.contents[0].contents[0],
                         Heading(level=3, contents=(Text('Item'),)))
        self.assertEqual(code, CodeBlock('# Literal\n'))
        self.assertEqual(child, Section(level=2, heading=(Text('Next'),)))

    def test_source_span_including_descendants(self):
        source = '# A\n\n### B\n\nbody\n\n# C'
        outer, final = parse_ast('\ufeff' + source.replace('\n', '\r\n')).contents
        self.assertEqual(outer.source, SourceSpan(0, source.index('body') + len('body\n')))
        self.assertEqual(outer.contents[0].source,
                         SourceSpan(source.index('###'), source.index('body') + len('body\n')))
        self.assertEqual(final.source, SourceSpan(source.rindex('# C'), len(source)))

    def test_section_is_immutable_and_copies_sequences(self):
        heading = [Text('T')]
        body = [Paragraph()]
        section = Section(level=1, heading=heading, contents=body)
        heading.clear()
        body.clear()
        self.assertEqual(section.heading, (Text('T'),))
        self.assertEqual(section.contents, (Paragraph(),))
        with self.assertRaises(FrozenInstanceError):
            section.level = 2

    def test_validation_and_manual_heading_compatibility(self):
        for level in (True, '2', 2.0):
            with self.assertRaises(TypeError):
                Section(level=level)
        for level in (0, 7):
            with self.assertRaises(ValueError):
                Section(level=level)
        for args in ({'heading': (Paragraph(),)}, {'contents': (Text('x'),)}):
            with self.assertRaises(TypeError):
                Section(level=1, **args)
        for child in (Heading(level=2), Section(level=1), Section(level=2)):
            with self.assertRaises(ValueError):
                Section(level=2, contents=(child,))
        for container in (BlockQuote, ListItem):
            with self.assertRaises(ValueError):
                container((Section(level=1),))
        self.assertEqual(Document((Heading(level=1),)).contents, (Heading(level=1),))

    def test_many_adjacent_sections_and_deep_heading(self):
        limit = sys.getrecursionlimit()
        document = parse_ast('# A\n' * 5000)
        self.assertEqual(len(document.contents), 5000)
        self.assertTrue(all(isinstance(n, Section) and not n.contents
                            for n in document.contents))
        document = parse_ast('# ' + '*' * 4000 + 'x' + '*' * 4000)
        node = document.contents[0].heading[0]
        for _ in range(2000):
            self.assertIsInstance(node, StrongEmphasis)
            node = node.contents[0]
        self.assertEqual(node, Text('x'))
        self.assertEqual(sys.getrecursionlimit(), limit)


class SectionJsonTests(unittest.TestCase):
    def test_json_shape_and_streaming(self):
        from mal_markdown import JsonSerializer, dump_json, parse, parse_json

        source = '# 日本語\n\n## **Child**\n\n> # Quote\n\n#'
        expected = {'type': 'root', 'contents': [
            {'type': 'section', 'level': 1, 'heading': [{'type': 'text', 'text': '日本語'}],
             'contents': [
                 {'type': 'section', 'level': 2, 'heading': [
                     {'type': 'strong_emphasis', 'contents': [{'type': 'text', 'text': 'Child'}]},
                 ], 'contents': [{'type': 'block_quote', 'contents': [
                     {'type': 'heading', 'level': 1, 'contents': [
                         {'type': 'text', 'text': 'Quote'},
                     ]},
                 ]}]},
             ]},
            {'type': 'section', 'level': 1, 'heading': [], 'contents': []},
        ]}
        self.assertEqual(parse(source), expected)
        serializer = JsonSerializer()
        ast = parse_ast(source)
        value = serializer.to_dict(ast)
        value['contents'][0]['heading'].clear()
        self.assertEqual(serializer.to_dict(ast), expected)
        for indent in (None, 0, 2, 4):
            text = json.dumps(expected, ensure_ascii=False, indent=indent,
                              separators=(',', ':') if indent is None else None)
            self.assertEqual(parse_json(source, indent=indent), text)
            fp = io.StringIO()
            self.assertIsNone(dump_json(source, fp, indent=indent))
            self.assertEqual(fp.getvalue(), text)
            fp = io.StringIO()
            serializer.dump(ast, fp, indent=indent)
            self.assertEqual(fp.getvalue(), text)

    def test_deep_title_dictionary_conversion(self):
        from mal_markdown import JsonSerializer
        node = Text('x')
        for _ in range(2000):
            node = StrongEmphasis((node,))
        doc = Document((Section(level=1, heading=(node,), contents=(Section(level=6),)),))
        value = JsonSerializer().to_dict(doc)['contents'][0]
        self.assertEqual(value['contents'][0]['level'], 6)
        heading = value['heading'][0]
        for _ in range(2000):
            self.assertEqual(heading['type'], 'strong_emphasis')
            heading = heading['contents'][0]
        self.assertEqual(heading, {'type': 'text', 'text': 'x'})
