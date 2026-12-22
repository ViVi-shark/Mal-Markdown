"""Semantic nodes for GitHub site syntax. Math is always opaque text."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar

from .attributes import freeze_attributes
from .base import BlockNode, InlineNode, Node, children_tuple, require_string
from .block import Section


def _nonempty(value: str, field: str, *, strip_chars: str | None = None) -> None:
    require_string(value, field)
    if not value.strip(strip_chars):
        raise ValueError(f"{field} must not be empty")


@dataclass(frozen=True, slots=True)
class FootnoteReference(InlineNode):
    type: ClassVar[str] = "footnote_reference"
    label: str
    attributes: Mapping[str, str] = field(default_factory=dict, hash=False, kw_only=True)

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        _nonempty(self.label, "label", strip_chars=" \t\r\n")
        freeze_attributes(self)


@dataclass(frozen=True, slots=True)
class Emoji(InlineNode):
    type: ClassVar[str] = "emoji"
    name: str

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        _nonempty(self.name, "name")


@dataclass(frozen=True, slots=True)
class InlineMath(InlineNode):
    type: ClassVar[str] = "inline_math"
    text: str

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, "text")


@dataclass(frozen=True, slots=True)
class MathBlock(BlockNode):
    type: ClassVar[str] = "math_block"
    text: str

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, "text")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Container(Node):
    contents: tuple[BlockNode, ...] = ()

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, 'contents', children_tuple(self.contents, BlockNode))
        if any(isinstance(child, (Section, Alert)) for child in self.contents):
            raise ValueError("sections and alerts cannot be nested in this block")


@dataclass(frozen=True, slots=True, kw_only=True)
class FootnoteDefinition(_Container):
    type: ClassVar[str] = "footnote_definition"
    label: str

    def __post_init__(self) -> None:
        _Container.__post_init__(self)
        _nonempty(self.label, "label", strip_chars=" \t\r\n")


@dataclass(frozen=True, slots=True, kw_only=True)
class Alert(_Container, BlockNode):
    type: ClassVar[str] = "alert"
    kind: str

    def __post_init__(self) -> None:
        _Container.__post_init__(self)
        require_string(self.kind, "kind")
        if self.kind not in ('note', 'tip', 'important', 'warning', 'caution'):
            raise ValueError("unsupported alert kind")
