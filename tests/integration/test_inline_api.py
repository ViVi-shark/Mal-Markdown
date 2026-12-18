"""Direct API and parser-state contracts not expressed by spec HTML cases."""
import unittest

from mal_markdown import InlineParser, MarkdownParser, parse_ast, parse_blocks, parse_inlines
from mal_markdown.parser.context import ParseContext
from mal_markdown.parser.inlines.scanner import InlineScanner
from mal_markdown.nodes import CodeSpan, Document, Link, SoftBreak, SourceSpan, Text


class InlineApiTests(unittest.TestCase):
    def test_direct_api_normalization_and_type_validation(self):
        # The inline API bypasses SourceReader, unlike official document cases.
        self.assertEqual(parse_inlines('  a\x00\r\nb\r  c  '),
                         (Text('a\ufffd'), SoftBreak(), Text('b'), SoftBreak(), Text('c')))
        with self.assertRaises(TypeError):
            parse_inlines(b'not a str')

    def test_reuse_and_empty_inline_state(self):
        parser = InlineParser()
        context = ParseContext()
        first = parser.parse('`x', context=context)
        self.assertEqual(parser.parse('', context=context), ())
        self.assertEqual(parser.parse('`y`', context=context), (CodeSpan('y'),))
        self.assertEqual(first, (Text('`x'),))
        self.assertEqual(len(context.references), 0)

    def test_document_api_retains_block_source_metadata(self):
        parser = MarkdownParser()
        document = parser.parse('> `x`\r\n')
        quote = document.contents[0]
        self.assertEqual(quote.source, SourceSpan(0, 6))
        self.assertEqual(quote.contents[0].source, SourceSpan(0, 6))
        self.assertIsNone(quote.contents[0].contents[0].source)
        self.assertEqual(document, parse_ast('> `x`\r\n'))
        self.assertEqual(parser.parse(''), Document())

    def test_cursor_rejects_nonadvancing_or_out_of_range_positions(self):
        scanner = InlineScanner('abc')
        for position in (-1, 0, 4):
            with self.subTest(position=position), self.assertRaises(ValueError):
                scanner.advance_to(position)
        self.assertEqual(scanner.position, 0)
        scanner.advance_to(3)
        self.assertTrue(scanner.done)

    def test_explicit_reference_context_and_document_isolation(self):
        # Reuse official example 529; this checks the direct API contract,
        # not a duplicate grammar scenario.
        from tests.conformance.test_stage2_blocks import CASES
        source = next(c['markdown'] for c in CASES if c['example'] == 529)
        context = ParseContext()
        blocks = parse_blocks(source, context=context)
        raw = blocks.contents[0].raw
        parser = InlineParser()
        self.assertEqual(parser.parse(raw, context=context),
                         (Link(contents=(Text('foo'),), destination='/url', title='title'),))
        self.assertEqual(parser.parse(raw), (Text(raw),))
        document_parser = MarkdownParser()
        document_parser.parse(source)
        self.assertEqual(document_parser.parse(raw).contents[0].contents, (Text(raw),))
