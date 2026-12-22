"""Queries on semantic nodes used by VFM figure parsing and rendering."""
from dataclasses import dataclass
from typing import ClassVar

from .base import BlockNode, InlineNode, Node, children_tuple, require_string
from .inline import HtmlInline, Image


def _comment(node: InlineNode) -> bool:
    return (isinstance(node, HtmlInline) and node.text.startswith('<!--')
            and node.text.endswith('-->'))


def lone_image_index(contents: tuple[InlineNode, ...]) -> int | None:
    """A single direct image, optionally adjacent to HTML comments.

    Text (even a space) and reference images prevent VFM figure conversion.
    Raw HTML safety affects emission, not recognition.
    """
    found = None
    for index, node in enumerate(contents):
        if _comment(node):
            continue
        if not isinstance(node, Image) or node.reference or found is not None:
            return None
        found = index
    return found


@dataclass(frozen=True, slots=True)
class InlineFootnote(InlineNode):
    """A VFM inline note; rendered numbering is not part of the AST."""

    type: ClassVar[str] = 'inline_footnote'
    contents: tuple[InlineNode, ...] = ()

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, 'contents', children_tuple(self.contents, InlineNode))


@dataclass(frozen=True, slots=True)
class FootnoteDefinitionPosition(BlockNode):
    """Definition placement for VFM DPUB, with the body in Document.footnotes."""

    type: ClassVar[str] = 'footnote_definition_position'
    label: str

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.label, 'label')
        if not self.label.strip(' \t\r\n'):
            raise ValueError('label must not be empty')
