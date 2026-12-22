"""Compose the two parsing phases without introducing a rendering dependency."""
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import cast

from .shared.blocks import (
    BlockDocument, BlockParser, RawBlockQuote, RawHeading, RawList, RawParagraph,
)
from .shared.blocks.model import (
    RawAlert, RawBlock, RawListItem, RawTable,
)
from ._syntax import Capture, LocalCapture, SyntaxRecorder, Window
from .shared.common.references import ReferenceDefinition
from .context import ParseContext, check_line_numbers
from .spec import MarkdownSpec, normalize_spec
from .sections import group_sections
from .vfm.slug import Slugger
from .vfm.front_matter import VfmFrontMatterError
from .shared.inlines import InlineParser
from .gfm.tables import resolve_table
from ..nodes import Alert, FootnoteDefinition
from ..nodes import BlockNode, BlockQuote, Document, Heading, Image, ListBlock, ListItem, Paragraph
from ..nodes import InlineNode
from ..nodes.vfm import lone_image_index


_Container = RawBlockQuote | RawList | RawListItem | RawAlert


@dataclass(slots=True)
class InlineCache:
    """One session's preceding inputs, with all document-wide inline dependencies."""
    references: Mapping[str, ReferenceDefinition] = field(default_factory=dict)
    footnotes: dict[str, str] = field(default_factory=dict)
    vfm_math: bool = True
    entries: dict[tuple[str, bool], tuple[LocalCapture, ...]] = field(default_factory=dict)


class MarkdownParser:
    """Produce a sectioned semantic AST for the selected specification."""

    def __init__(self, *, spec: str = MarkdownSpec.COMMONMARK,
                 line_numbers: bool = False, vfm_math: bool = True) -> None:
        self.line_numbers = check_line_numbers(line_numbers)
        self.spec = normalize_spec(spec)
        self.vfm_math = vfm_math
        # Validate once even for an empty highlight window.
        ParseContext(spec=self.spec, vfm_math=vfm_math)
        self.blocks = BlockParser()
        self.inlines = InlineParser()

    def parse(self, source: str, *, spec: str | None = None,
              line_numbers: bool | None = None) -> Document:
        """Return a semantic AST; reference state is fresh for each document."""
        context = ParseContext(
            spec=self.spec if spec is None else spec,
            line_numbers=self.line_numbers if line_numbers is None else line_numbers,
            vfm_math=self.vfm_math,
        )
        return self._parse(source, context)

    def _syntax_only(self, source: str, window: Window | None,
                     cache: InlineCache | None = None) -> tuple[Capture, ...]:
        """Resolve references globally, then scan only requested inline inputs."""
        context = ParseContext(spec=self.spec, vfm_math=self.vfm_math)
        syntax = context._syntax = SyntaxRecorder(source, window)
        # All committed paragraphs, headings and cells are bound by the block
        # rules. No semantic block tree or section grouping is needed here.
        references = self.blocks.parse(source, context=context).references
        syntax.content_starts.clear()
        previous: dict[tuple[str, bool], tuple[LocalCapture, ...]] = {}
        current: dict[tuple[str, bool], tuple[LocalCapture, ...]] = {}
        if (cache is not None and references == cache.references
                and context.footnotes == cache.footnotes
                and context._vfm_math_enabled == cache.vfm_math):
            previous = cache.entries
        for key in list(syntax.fragments):
            fragment = syntax.fragments[key]
            raw = fragment.raw
            cache_key = (raw, self.spec == MarkdownSpec.VFM and isinstance(key, tuple))
            saved = previous.get(cache_key) if cache is not None else None
            if saved is not None:
                del syntax.fragments[key]
                for item in saved:
                    fragment.record(*item)
                fragment.finish()
                current[cache_key] = saved
            else:
                if cache is not None:
                    fragment.log = []
                self.inlines._parse_fragment(raw, context, None, key)
                if fragment.log is not None:
                    current[cache_key] = tuple(fragment.log)
        if cache is not None:
            cache.references = references
            cache.footnotes = context.footnotes
            cache.vfm_math = context._vfm_math_enabled
            cache.entries = current
        return syntax.finish()

    def _parse_with_syntax(
        self, source: str, window: Window | None = None,
    ) -> tuple[Document, tuple[Capture, ...]]:
        """Collect source ranges and the semantic document in a single parse."""
        context = ParseContext(spec=self.spec, line_numbers=self.line_numbers,
                               vfm_math=self.vfm_math)
        context._syntax = SyntaxRecorder(source, window)
        document = self._parse(source, context)
        return document, context._syntax.finish()

    def _parse(self, source: str, context: ParseContext) -> Document:
        blocks = self.blocks.parse(source, context=context)
        return self._document(blocks, context)

    def _document(self, blocks: BlockDocument, context: ParseContext) -> Document:
        # Postorder traversal: completed children are collected by their parent.
        # No Python call-stack depth depends on Markdown nesting depth.
        slugger = Slugger() if context.spec == MarkdownSpec.VFM else None
        ends: set[int] = set()
        body = self._convert(blocks.contents, context, slugger, ends)
        notes = tuple(FootnoteDefinition(
            label=note.label, source=note.source, line=note.line,
            contents=self._convert(note.contents, context, slugger, ends),
        ) for note in blocks.footnotes)
        return Document(group_sections(body,
                                       section_ends=ends if slugger is not None else None),
                        footnotes=notes, link_definitions=blocks.link_definitions,
                        front_matter=blocks.front_matter, line=blocks.line)

    def _convert(self, blocks: tuple[RawBlock, ...],
                 context: ParseContext, slugger: Slugger | None = None,
                 ends: set[int] | None = None) -> tuple[BlockNode, ...]:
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
                    item_contents = cast(tuple[BlockNode, ...], tuple(output))
                    if slugger is not None:
                        item_contents = group_sections(item_contents, section_ends=ends)
                    node = ListItem(item_contents,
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
                                                    child.source.start,
                                                    preserve_trailing=slugger is not None)
                if slugger is not None:
                    body = self._figure_caption(body, context)
                output.append(Paragraph(body, source=child.source, line=child.line))
            elif isinstance(child, RawHeading):
                title = self.inlines._parse_fragment(child.raw, context, child.line,
                                                     child.source.start)
                heading = Heading(level=child.level, contents=title,
                                  source=child.source, line=child.line,
                                  attributes=child.attributes, standalone=child.standalone)
                if slugger is not None:
                    heading = replace(heading, attributes={
                        **heading.attributes, 'id': slugger.slug(heading),
                    })
                    if child.section_end and ends is not None:
                        ends.add(child.source.start)
                output.append(heading)
            else:
                output.append(child)
        raise AssertionError('missing document frame')

    def _figure_caption(self, contents: tuple[InlineNode, ...],
                        parent: ParseContext) -> tuple[InlineNode, ...]:
        index = lone_image_index(contents)
        if index is None:
            return contents
        image = contents[index]
        assert isinstance(image, Image)
        if not image.alt_text:
            return contents
        # VFM re-parses the decoded alt text as its own Markdown input and
        # uses the first paragraph. Keep both forms so render-time options
        # can change the projection without importing a parser into renderers.
        # No recursive figure conversion: nested images are inline content.
        context = ParseContext(spec=MarkdownSpec.VFM, vfm_math=parent._vfm_math_enabled)
        try:
            parsed = self.blocks.parse(image.alt_text, context=context)
        except VfmFrontMatterError:
            return contents
        if not parsed.contents or not isinstance(parsed.contents[0], RawParagraph):
            return contents
        caption = self.inlines._parse_fragment(parsed.contents[0].raw, context, None, None,
                                               preserve_trailing=True)
        return (*contents[:index], replace(image, caption_contents=caption),
                *contents[index + 1:])


def parse_ast(source: str, *, spec: str = MarkdownSpec.COMMONMARK,
              line_numbers: bool = False, vfm_math: bool = True) -> Document:
    """Parse a Markdown document into its semantic AST."""
    return MarkdownParser(spec=spec, line_numbers=line_numbers, vfm_math=vfm_math).parse(source)
