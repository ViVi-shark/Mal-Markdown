"""Semantic block nodes for CommonMark 0.31.2."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar

from .attributes import freeze_attributes
from .base import (
    BlockNode, InlineNode, Node, children_tuple, require_optional_string,
    require_string,
)


@dataclass(frozen=True, slots=True)
class _InlineBlock(BlockNode):
    contents: tuple[InlineNode, ...] = ()

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, InlineNode))


@dataclass(frozen=True, slots=True)
class Paragraph(_InlineBlock):
    type: ClassVar[str] = "paragraph"


@dataclass(frozen=True, slots=True, kw_only=True)
class Heading(_InlineBlock):
    type: ClassVar[str] = "heading"
    level: int
    attributes: Mapping[str, str] = field(default_factory=dict, hash=False)
    standalone: bool = False

    def __post_init__(self) -> None:
        _InlineBlock.__post_init__(self)
        freeze_attributes(self)
        if type(self.standalone) is not bool:
            raise TypeError("standalone must be a boolean")
        if type(self.level) is not int:
            raise TypeError("heading level must be an integer")
        if not 1 <= self.level <= 6:
            raise ValueError("heading level must be between 1 and 6")


@dataclass(frozen=True, slots=True, kw_only=True)
class Section(BlockNode):
    """A document section introduced by a heading; lower headings nest inside."""

    type: ClassVar[str] = "section"
    level: int
    heading: tuple[InlineNode, ...] = ()
    heading_attributes: Mapping[str, str] = field(default_factory=dict, hash=False)
    contents: tuple[BlockNode, ...] = ()

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        if type(self.level) is not int:
            raise TypeError("section level must be an integer")
        if not 1 <= self.level <= 6:
            raise ValueError("section level must be between 1 and 6")
        freeze_attributes(self, "heading_attributes")
        object.__setattr__(self, "heading", children_tuple(self.heading, InlineNode))
        object.__setattr__(self, "contents", children_tuple(self.contents, BlockNode))
        for child in self.contents:
            if isinstance(child, Heading) and not child.standalone:
                raise ValueError("section headings must be represented by child sections")
            if isinstance(child, Section) and child.level <= self.level:
                raise ValueError("child section level must be greater than parent level")


@dataclass(frozen=True, slots=True)
class ThematicBreak(BlockNode):
    type: ClassVar[str] = "thematic_break"


@dataclass(frozen=True, slots=True)
class BlockQuote(BlockNode):
    type: ClassVar[str] = "block_quote"
    contents: tuple[BlockNode, ...] = ()

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, BlockNode))
        if any(isinstance(child, Section) for child in self.contents):
            raise ValueError("sections belong to the document outline")


@dataclass(frozen=True, slots=True)
class ListItem(Node):
    """A list-only container; cannot appear as an ordinary block."""

    type: ClassVar[str] = "list_item"
    contents: tuple[BlockNode, ...] = ()
    checked: bool | None = None

    def __post_init__(self) -> None:
        if self.checked is not None:
            if type(self.checked) is not bool:
                raise TypeError("checked must be a boolean or None")
            if not self.contents or not isinstance(self.contents[0], Paragraph):
                raise ValueError("a task item requires an initial paragraph")
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, BlockNode))
        if any(isinstance(child, Section) and not child.heading_attributes
               for child in self.contents):
            raise ValueError("sections belong to the document outline")


@dataclass(frozen=True, slots=True, kw_only=True)
class ListBlock(BlockNode):
    type: ClassVar[str] = "list"
    contents: tuple[ListItem, ...]
    ordered: bool
    tight: bool
    start: int | None = None

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, ListItem))
        if not self.contents:
            raise ValueError("a list must have at least one item")
        if type(self.ordered) is not bool or type(self.tight) is not bool:
            raise TypeError("ordered and tight must be booleans")
        if self.ordered:
            if type(self.start) is not int:
                raise TypeError("ordered lists require an integer start")
            if not 0 <= self.start <= 999_999_999:
                raise ValueError("ordered list start must be in 0..999999999")
        elif self.start is not None:
            raise ValueError("unordered lists must not have a start")


@dataclass(frozen=True, slots=True)
class CodeBlock(BlockNode):
    type: ClassVar[str] = "code_block"
    text: str
    info: str | None = None
    language: str | None = field(default=None, kw_only=True)
    caption: str | None = field(default=None, kw_only=True)
    attributes: Mapping[str, str] = field(default_factory=dict, hash=False, kw_only=True)

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, "text")
        require_optional_string(self.info, "info")
        require_optional_string(self.language, "language")
        require_optional_string(self.caption, "caption")
        freeze_attributes(self)


@dataclass(frozen=True, slots=True)
class HtmlBlock(BlockNode):
    type: ClassVar[str] = "html_block"
    text: str
    tagfilter: bool | None = None

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, "text")
        if self.tagfilter is not None and self.tagfilter is not True:
            raise ValueError("tagfilter must be True or None")
