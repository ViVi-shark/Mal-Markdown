"""Intermediate block tree, separate from the fully parsed semantic AST."""

from __future__ import annotations
from dataclasses import dataclass, field
from collections.abc import Mapping
from types import MappingProxyType

from ..common.references import ReferenceDefinition
from typing import ClassVar, TypeAlias

from ....nodes import (
    CodeBlock, FootnoteDefinitionPosition, HtmlBlock, LinkDefinition, MathBlock, SourceSpan,
    Shortcode, ThematicBreak,
    VfmYamlFrontMatter, GitHubYamlFrontMatter,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Located:
    line: int | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class RawParagraph(_Located):
    type: ClassVar[str] = "paragraph"
    raw: str
    source: SourceSpan
    skipped_lines: int = field(default=0, compare=False)


@dataclass(frozen=True, slots=True)
class RawHeading(_Located):
    type: ClassVar[str] = "heading"
    raw: str
    level: int
    source: SourceSpan
    attributes: Mapping[str, str] = field(default_factory=dict, kw_only=True, hash=False)
    standalone: bool = field(default=False, kw_only=True)
    section_end: bool = field(default=False, kw_only=True)
    atx: bool = field(default=False, kw_only=True)

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", MappingProxyType(dict(self.attributes)))


@dataclass(frozen=True, slots=True)
class RawTable(_Located):
    type: ClassVar[str] = "table"
    alignments: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    source: SourceSpan


LeafBlock: TypeAlias = (
    RawTable | RawParagraph | RawHeading | CodeBlock | HtmlBlock | ThematicBreak | MathBlock
    | FootnoteDefinitionPosition | Shortcode
)


@dataclass(frozen=True, slots=True)
class RawAlert(_Located):
    type: ClassVar[str] = "alert"
    kind: str
    contents: tuple[RawBlock, ...]
    source: SourceSpan


@dataclass(frozen=True, slots=True)
class RawFootnoteDefinition(_Located):
    type: ClassVar[str] = "footnote_definition"
    label: str
    contents: tuple[RawBlock, ...]
    source: SourceSpan


@dataclass(frozen=True, slots=True)
class RawBlockQuote(_Located):
    type: ClassVar[str] = "block_quote"
    contents: tuple[RawBlock, ...]
    source: SourceSpan


@dataclass(frozen=True, slots=True)
class RawListItem(_Located):
    type: ClassVar[str] = "list_item"
    contents: tuple[RawBlock, ...]
    source: SourceSpan
    checked: bool | None = None


@dataclass(frozen=True, slots=True)
class RawList(_Located):
    type: ClassVar[str] = "list"
    contents: tuple[RawListItem, ...]
    ordered: bool
    tight: bool
    start: int | None
    source: SourceSpan


RawBlock: TypeAlias = LeafBlock | RawBlockQuote | RawList | RawAlert


@dataclass(frozen=True, slots=True)
class BlockDocument(_Located):
    """Complete block tree with raw inline text and normalized reference keys."""

    type: ClassVar[str] = "root"
    contents: tuple[RawBlock, ...] = ()
    references: Mapping[str, ReferenceDefinition] = field(
        default_factory=lambda: MappingProxyType({}))
    footnotes: tuple[RawFootnoteDefinition, ...] = ()
    link_definitions: tuple[LinkDefinition, ...] = ()
    front_matter: GitHubYamlFrontMatter | VfmYamlFrontMatter | None = None
