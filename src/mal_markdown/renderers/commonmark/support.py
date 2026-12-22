"""Check output capabilities without descending into omitted subtrees."""
from collections.abc import Iterator
from dataclasses import dataclass

from ...nodes import (
    BlockQuote, CodeBlock, CodeSpan, Document, Emphasis, HardBreak, Heading,
    HtmlBlock, HtmlInline, Image, Link, ListBlock, ListItem, Node, Paragraph,
    Section, SoftBreak, StrongEmphasis, Text, ThematicBreak,
)


@dataclass(frozen=True, slots=True)
class Capabilities:
    containers: tuple[type[Node], ...] = (
        Paragraph, Heading, BlockQuote, ListBlock, ListItem, Emphasis, StrongEmphasis, Link, Image,
    )
    leaves: tuple[type[Node], ...] = (
        Text, CodeSpan, CodeBlock, HardBreak, SoftBreak, ThematicBreak, HtmlBlock, HtmlInline,
    )
    tasks: bool = False
    attributes: bool = False
    figure_metadata: bool = False

    def unsupported_nodes(self, document: Document) -> Iterator[tuple[Node, str]]:
        metadata = document.front_matter
        if metadata is not None and not isinstance(metadata, self.leaves):
            yield metadata, type(metadata).__name__
        stack: list[Iterator[Node]] = [iter(document.footnotes), iter(document.contents)]
        while stack:
            node = next(stack[-1], None)
            if node is None:
                stack.pop()
            elif isinstance(node, Section):
                if not self.attributes and node.heading_attributes:
                    yield node, "Section.heading_attributes"
                stack.append(iter(node.contents))
                stack.append(iter(node.heading))
            elif isinstance(node, self.containers):
                if not self.attributes and getattr(node, 'attributes', None):
                    yield node, type(node).__name__ + '.attributes'
                if not self.figure_metadata and isinstance(node, Image) and (
                        node.alt_text is not None or node.reference
                        or node.caption_contents is not None):
                    yield node, 'Image VFM description'
                if not self.tasks and isinstance(node, ListItem) and node.checked is not None:
                    yield node, 'ListItem.checked'
                stack.append(iter(getattr(node, 'contents')))
            elif not self.figure_metadata and isinstance(node, CodeBlock) and node.caption:
                yield node, "CodeBlock.caption"
                if not self.attributes and node.attributes:
                    yield node, "CodeBlock.attributes"
            elif not self.attributes and getattr(node, "attributes", None):
                yield node, type(node).__name__ + ".attributes"
            elif not isinstance(node, self.leaves):
                yield node, type(node).__name__
