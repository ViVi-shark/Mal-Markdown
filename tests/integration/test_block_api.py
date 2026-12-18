"""Stage-2 API contracts and input forms absent from the official fixture."""

import unittest

from mal_markdown import BlockParser, parse_blocks
from mal_markdown.parser.blocks import BlockDocument, RawHeading, RawParagraph
from mal_markdown.nodes import CodeBlock, Document, SourceSpan


class BlockApiTests(unittest.TestCase):
    def test_normalized_spans_not_synthetic_newline(self):
        doc = parse_blocks('\ufeff# x\r\n\r    y\x00')
        self.assertEqual(doc, BlockDocument((RawHeading('x', 1, SourceSpan(0, 4)),
                                             CodeBlock(text='y\ufffd\n', source=SourceSpan(5, 11)))))
        self.assertEqual(doc.contents[0].source, SourceSpan(0, 4))
        self.assertEqual(doc.contents[1].source, SourceSpan(5, 11))

    def test_parser_reuse_and_empty_document(self):
        parser = BlockParser()
        first = parser.parse('unclosed\n```\nbody')
        empty = parser.parse('')
        self.assertEqual(empty, BlockDocument())
        self.assertEqual(first.contents[-1].text, 'body\n')
        last = parser.parse('plain')
        self.assertEqual(last.contents, (RawParagraph('plain', SourceSpan(0, 5)),))
        self.assertNotIsInstance(last, Document)

    def test_partial_tab_in_fenced_body_at_eof(self):
        # The official fence examples cover indentation with spaces, but not
        # a partially consumed tab in a root fence with no final line ending.
        node = parse_blocks('  ~~~\n\tfoo\tbar').contents[0]
        self.assertEqual(node.text, '  foo\tbar\n')
        self.assertEqual(node.source, SourceSpan(0, 14))

    def test_html_eof_literal_and_span(self):
        node = parse_blocks('<div>\rraw').contents[0]
        self.assertEqual(node.text, '<div>\nraw\n')
        self.assertEqual(node.source, SourceSpan(0, 9))


class ContainerApiTests(unittest.TestCase):
    """Metadata and document-scope contracts not visible in expected HTML."""

    def test_reference_snapshot_and_context_isolation(self):
        from mal_markdown.parser.context import ParseContext
        from mal_markdown.parser.common.references import ReferenceDefinition

        context = ParseContext()
        parser = BlockParser()
        doc = parser.parse('[x]: /first', context=context)
        self.assertEqual(doc.references['x'], ReferenceDefinition('/first'))
        self.assertEqual(context.references.resolve('X'), ReferenceDefinition('/first'))
        context.references.register('other', ReferenceDefinition('/other'))
        self.assertNotIn('other', doc.references)
        with self.assertRaises(TypeError):
            doc.references['x'] = ReferenceDefinition('/changed')
        self.assertEqual(dict(parser.parse('plain').references), {})

    def test_container_physical_spans(self):
        from mal_markdown.parser.blocks import RawBlockQuote, RawList

        source = '> - a\r\n>   b\r\n\r\nend'
        quote, paragraph = parse_blocks(source).contents
        self.assertIsInstance(quote, RawBlockQuote)
        self.assertEqual(quote.source, SourceSpan(0, 12))
        listing = quote.contents[0]
        self.assertIsInstance(listing, RawList)
        self.assertEqual(listing.source, quote.source)
        item = listing.contents[0]
        self.assertEqual(item.source, quote.source)
        self.assertEqual(item.contents[0].source, quote.source)
        self.assertEqual(paragraph.source, SourceSpan(13, 16))
