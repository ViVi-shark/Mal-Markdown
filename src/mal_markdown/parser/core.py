"""Compose the two parsing phases without introducing a rendering dependency."""
from collections.abc import Iterator
from typing import cast

from .shared.blocks import (
    BlockDocument, BlockParser, RawBlockQuote, RawHeading, RawList, RawParagraph,
)
from .shared.blocks.model import (
    RawAlert, RawBlock, RawListItem, RawTable,
)
from ._syntax import Capture, SyntaxRecorder
from .context import ParseContext, check_line_numbers
from .spec import MarkdownSpec, normalize_spec
from .sections import group_sections
from .shared.inlines import InlineParser
from .gfm.tables import resolve_table
from ..nodes import Alert, FootnoteDefinition
from ..nodes import BlockNode, BlockQuote, Document, Heading, ListBlock, ListItem, Paragraph


_Container = RawBlockQuote | RawList | RawListItem | RawAlert


class MarkdownParser:
    """Produce a sectioned semantic AST for the selected specification."""

    def __init__(self, *, spec: str = MarkdownSpec.COMMONMARK,
                 line_numbers: bool = False) -> None:
        self.line_numbers = check_line_numbers(line_numbers)
        self.spec = normalize_spec(spec)
        self.blocks = BlockParser()
        self.inlines = InlineParser()

    def parse(self, source: str, *, spec: str | None = None,
              line_numbers: bool | None = None) -> Document:
        """Return a semantic AST; reference state is fresh for each document."""
        context = ParseContext(
            spec=self.spec if spec is None else spec,
            line_numbers=self.line_numbers if line_numbers is None else line_numbers,
        )
        return self._parse(source, context)

    def _parse_with_syntax(self, source: str) -> tuple[Document, tuple[Capture, ...]]:
        """Internal entry point for testing source tracking with the normal parser."""
        context = ParseContext(spec=self.spec, line_numbers=self.line_numbers)
        context._syntax = SyntaxRecorder(source)
        document = self._parse(source, context)
        return document, context._syntax.finish()

    def _parse(self, source: str, context: ParseContext) -> Document:
        blocks = self.blocks.parse(source, context=context)
        return self._document(blocks, context)

    def _document(self, blocks: BlockDocument, context: ParseContext) -> Document:
        # Postorder traversal: completed children are collected by their parent.
        # No Python call-stack depth depends on Markdown nesting depth.
        notes = tuple(FootnoteDefinition(
            label=note.label, source=note.source, line=note.line,
            contents=self._convert(note.contents, context),
        ) for note in blocks.footnotes)
        return Document(group_sections(self._convert(blocks.contents, context)),
                        footnotes=notes, link_definitions=blocks.link_definitions,
                        line=blocks.line)

    def _convert(self, blocks: tuple[RawBlock, ...],
                 context: ParseContext) -> tuple[BlockNode, ...]:
        # Each entry is (container to finish, iterator over its children, output).
        # A None container represents the document root.
        stack: list[tuple[_Container | None,
                          Iterator[RawBlock | RawListItem], list[BlockNode | ListItem]]] = [
            (None, iter(blocks), [])
        ]
        while stack:
            parent, children, output = stack[-1]
            child = next(children, None)
            if child is None:
                stack.pop()
                if parent is None:
                    return cast(tuple[BlockNode, ...], tuple(output))
                if isinstance(parent, RawBlockQuote):
                    node: BlockNode | ListItem = BlockQuote(
                        cast(tuple[BlockNode, ...], tuple(output)),
                        source=parent.source, line=parent.line)
                elif isinstance(parent, RawAlert):
                    node = Alert(kind=parent.kind, source=parent.source, line=parent.line,
                                 contents=cast(tuple[BlockNode, ...], tuple(output)))
                elif isinstance(parent, RawListItem):
                    node = ListItem(cast(tuple[BlockNode, ...], tuple(output)),
                                    source=parent.source, line=parent.line, checked=parent.checked)
                else:
                    node = ListBlock(
                        contents=cast(tuple[ListItem, ...], tuple(output)),
                        ordered=parent.ordered, tight=parent.tight,
                        start=parent.start, source=parent.source, line=parent.line,
                    )
                stack[-1][2].append(node)
            elif isinstance(child, _Container):
                stack.append((child, iter(child.contents), []))
            elif isinstance(child, RawTable):
                output.append(resolve_table(child, self.inlines, context))
            elif isinstance(child, RawParagraph):
                first = None if child.line is None else child.line + child.skipped_lines
                body = self.inlines._parse_fragment(child.raw, context, first,
                                                    child.source.start)
                output.append(Paragraph(body, source=child.source, line=child.line))
            elif isinstance(child, RawHeading):
                title = self.inlines._parse_fragment(child.raw, context, child.line,
                                                     child.source.start)
                output.append(Heading(level=child.level, contents=title,
                                      source=child.source, line=child.line))
            else:
                output.append(child)
        raise AssertionError('missing document frame')


def parse_ast(source: str, *, spec: str = MarkdownSpec.COMMONMARK,
              line_numbers: bool = False) -> Document:
    """Parse a Markdown document into its semantic AST."""
    return MarkdownParser(spec=spec, line_numbers=line_numbers).parse(source)
