"""Structural invariants for every public node kind."""

import unittest
from dataclasses import FrozenInstanceError

from mal_markdown.nodes import (
    BlockNode, BlockQuote, CodeBlock, CodeSpan, Document, Emphasis, HardBreak,
    Heading, HtmlBlock, HtmlInline, Image, InlineNode, Link, ListBlock, ListItem,
    Node, Paragraph, SoftBreak, SourceSpan, StrongEmphasis, Text,
)


class NodeTests(unittest.TestCase):
    def test_all_inline_kinds(self):
        cases = [
            (Text("x"), "text"), (CodeSpan("x"), "code_span"),
            (HtmlInline("<i>"), "html_inline"), (Emphasis([Text("x")]), "emphasis"),
            (StrongEmphasis([Text("x")]), "strong_emphasis"),
            (Link(destination="/"), "link"), (Image(destination="img"), "image"),
            (HardBreak(), "hard_break"), (SoftBreak(), "soft_break"),
        ]
        for node, kind in cases:
            with self.subTest(kind=kind):
                self.assertIsInstance(node, InlineNode)
                self.assertEqual(node.type, kind)

    def test_all_block_kinds(self):
        cases = [
            (Paragraph(), "paragraph"), (Heading(level=1), "heading"),
            (BlockQuote(), "block_quote"), (CodeBlock("x"), "code_block"),
            (HtmlBlock("<div>"), "html_block"),
            (ListBlock(contents=[ListItem()], ordered=False, tight=True), "list"),
        ]
        from mal_markdown.nodes import ThematicBreak
        cases.append((ThematicBreak(), "thematic_break"))
        for node, kind in cases:
            with self.subTest(kind=kind):
                self.assertIsInstance(node, BlockNode)
                self.assertEqual(node.type, kind)
        self.assertEqual(ListItem().type, "list_item")

    def test_nested_structure(self):
        text = Text("日本語")
        para = Paragraph([Emphasis([StrongEmphasis([text])])])
        item = ListItem([para])
        listing = ListBlock(contents=[item], ordered=True, tight=False, start=2)
        doc = Document([BlockQuote([listing])])
        self.assertIs(doc.contents[0].contents[0].contents[0], item)
        self.assertEqual(listing.start, 2)

    def test_empty_document(self):
        self.assertEqual(Document().contents, ())

    def test_empty_heading_and_list_item(self):
        self.assertEqual(Heading(level=1).contents, ())
        self.assertEqual(ListItem().contents, ())

    def test_children_are_copied_and_frozen(self):
        children = [Text("a")]
        para = Paragraph(children)
        children.append(Text("b"))
        self.assertEqual(para.contents, (Text("a"),))
        with self.assertRaises(FrozenInstanceError):
            para.contents = ()

    def test_invalid_child_categories(self):
        constructors = [lambda: Document([Text("x")]), lambda: Paragraph([Paragraph()]),
                        lambda: BlockQuote([ListItem()]), lambda: ListItem([Text("x")]),
                        lambda: Emphasis([Heading(level=1)]), lambda: Link(destination="x", contents=[Paragraph()]),
                        lambda: ListBlock(contents=[Paragraph()], ordered=False, tight=True),
                        lambda: Document([ListItem()]), lambda: Paragraph("x")]
        for constructor in constructors:
            with self.subTest(constructor=constructor), self.assertRaises(TypeError):
                constructor()

    def test_abstract_node_types(self):
        for cls in (Node, BlockNode, InlineNode):
            with self.subTest(cls=cls), self.assertRaises(TypeError):
                cls()

    def test_heading_range(self):
        for level in range(1, 7):
            self.assertEqual(Heading(level=level).level, level)
        for level in (0, 7):
            with self.assertRaises(ValueError):
                Heading(level=level)
        for level in (True, 1.0, "1"):
            with self.assertRaises(TypeError):
                Heading(level=level)

    def test_list_fields(self):
        for start in (0, 999_999_999):
            self.assertEqual(ListBlock(contents=[ListItem()], ordered=True, tight=True, start=start).start, start)
        for start in (-1, 1_000_000_000):
            with self.assertRaises(ValueError):
                ListBlock(contents=[ListItem()], ordered=True, tight=True, start=start)
        for start in (None, True, "1"):
            with self.assertRaises(TypeError):
                ListBlock(contents=[ListItem()], ordered=True, tight=True, start=start)
        with self.assertRaises(ValueError):
            ListBlock(contents=[ListItem()], ordered=False, tight=True, start=1)
        with self.assertRaises(ValueError):
            ListBlock(contents=[], ordered=False, tight=True)
        for ordered, tight in [(1, True), (False, 1)]:
            with self.assertRaises(TypeError):
                ListBlock(contents=[ListItem()], ordered=ordered, tight=tight)

    def test_string_fields(self):
        for constructor in (lambda: Text(1), lambda: CodeBlock("x", info=1),
                            lambda: HtmlBlock(None), lambda: Link(destination=None),
                            lambda: Image(destination="x", title=1)):
            with self.subTest(constructor=constructor), self.assertRaises(TypeError):
                constructor()
        self.assertEqual(Link(destination="", title="").title, "")
        self.assertIsNone(Image(destination="").title)

    def test_source_span(self):
        self.assertEqual(Text("x", source=SourceSpan(0, 1)), Text("x"))
        self.assertEqual(SourceSpan(0, 0).end, 0)
        for start, end in [(-1, 0), (2, 1)]:
            with self.assertRaises(ValueError):
                SourceSpan(start, end)
        with self.assertRaises(TypeError):
            SourceSpan(True, 2)
        with self.assertRaises(TypeError):
            Text("x", source=(0, 1))
