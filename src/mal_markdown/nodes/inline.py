"""Semantic inline nodes for CommonMark 0.31.2."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar

from .attributes import freeze_attributes
from .base import InlineNode, Node, children_tuple, require_optional_string, require_string


@dataclass(frozen=True, slots=True)
class _TextInline(InlineNode):
    text: str

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, "text")


@dataclass(frozen=True, slots=True)
class Text(_TextInline):
    type: ClassVar[str] = "text"


@dataclass(frozen=True, slots=True)
class CodeSpan(_TextInline):
    type: ClassVar[str] = "code_span"
    attributes: Mapping[str, str] = field(default_factory=dict, hash=False, kw_only=True)

    def __post_init__(self) -> None:
        _TextInline.__post_init__(self)
        freeze_attributes(self)


@dataclass(frozen=True, slots=True)
class HtmlInline(_TextInline):
    type: ClassVar[str] = "html_inline"
    tagfilter: bool | None = None

    def __post_init__(self) -> None:
        _TextInline.__post_init__(self)
        if self.tagfilter is not None and self.tagfilter is not True:
            raise ValueError("tagfilter must be True or None")


@dataclass(frozen=True, slots=True)
class _InlineContainer(InlineNode):
    contents: tuple[InlineNode, ...] = ()
    attributes: Mapping[str, str] = field(default_factory=dict, hash=False, kw_only=True)

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, InlineNode))
        freeze_attributes(self)


@dataclass(frozen=True, slots=True)
class Emphasis(_InlineContainer):
    type: ClassVar[str] = "emphasis"


@dataclass(frozen=True, slots=True)
class StrongEmphasis(_InlineContainer):
    type: ClassVar[str] = "strong_emphasis"


@dataclass(frozen=True, slots=True, kw_only=True)
class _ResourceInline(_InlineContainer):
    destination: str
    title: str | None = None

    def __post_init__(self) -> None:
        _InlineContainer.__post_init__(self)
        require_string(self.destination, "destination")
        require_optional_string(self.title, "title")


@dataclass(frozen=True, slots=True)
class Link(_ResourceInline):
    """Inline, reference, and automatic links share this semantic node."""

    type: ClassVar[str] = "link"


@dataclass(frozen=True, slots=True)
class Image(_ResourceInline):
    """Image description plus optional VFM literal and reparsed caption data."""

    type: ClassVar[str] = "image"
    alt_text: str | None = field(default=None, kw_only=True)
    reference: bool = field(default=False, kw_only=True)
    caption_contents: tuple[InlineNode, ...] | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        _ResourceInline.__post_init__(self)
        require_optional_string(self.alt_text, 'alt_text')
        if type(self.reference) is not bool:
            raise TypeError('reference must be a boolean')
        if self.caption_contents is not None:
            object.__setattr__(self, 'caption_contents',
                               children_tuple(self.caption_contents, InlineNode))


@dataclass(frozen=True, slots=True)
class HardBreak(InlineNode):
    type: ClassVar[str] = "hard_break"


@dataclass(frozen=True, slots=True)
class SoftBreak(InlineNode):
    type: ClassVar[str] = "soft_break"


@dataclass(frozen=True, slots=True, kw_only=True)
class Ruby(InlineNode):
    """VFM ruby: parsed base text and a literal reading."""

    type: ClassVar[str] = 'ruby'
    contents: tuple[InlineNode, ...]
    reading: str

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, 'contents', children_tuple(self.contents, InlineNode))
        require_string(self.reading, 'reading')
