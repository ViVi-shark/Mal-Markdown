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


@dataclass(frozen=True, slots=True)
class DisplayMath(InlineNode):
    """A VFM double-dollar formula: display style, but inline AST placement."""

    type: ClassVar[str] = 'display_math'
    text: str

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, 'text')


@dataclass(frozen=True, slots=True)
class Shortcode(BlockNode):
    """A VFM block shortcode. Only the exact identifier toc emits HTML."""

    type: ClassVar[str] = 'shortcode'
    identifier: str
    arguments: str = ''

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.identifier, 'identifier')
        require_string(self.arguments, 'arguments')
        if not self.identifier or any(c.isspace() for c in self.identifier):
            raise ValueError('identifier must be a nonempty word')
