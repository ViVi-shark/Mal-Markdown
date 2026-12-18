"""Additional semantic nodes defined by GitHub Flavored Markdown."""
from dataclasses import dataclass
from typing import ClassVar

from .base import BlockNode, InlineNode, Node, children_tuple
from .inline import _InlineContainer


@dataclass(frozen=True, slots=True)
class Strikethrough(_InlineContainer):
    type: ClassVar[str] = "strikethrough"


@dataclass(frozen=True, slots=True)
class TableCell(Node):
    type: ClassVar[str] = "table_cell"
    contents: tuple[InlineNode, ...] = ()

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, InlineNode))


@dataclass(frozen=True, slots=True)
class TableRow(Node):
    type: ClassVar[str] = "table_row"
    contents: tuple[TableCell, ...]

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, TableCell))
        if not self.contents:
            raise ValueError("a table row needs at least one cell")


@dataclass(frozen=True, slots=True, kw_only=True)
class Table(BlockNode):
    """Row zero is the header. Alignment is a property of the column."""

    type: ClassVar[str] = "table"
    alignments: tuple[str, ...]
    contents: tuple[TableRow, ...]

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        object.__setattr__(self, "contents", children_tuple(self.contents, TableRow))
        if not isinstance(self.alignments, (tuple, list)):
            raise TypeError("alignments must be a list or tuple")
        object.__setattr__(self, "alignments", tuple(self.alignments))
        if not self.contents:
            raise ValueError("a table requires a header")
        if any(a not in ("none", "left", "center", "right") for a in self.alignments):
            raise ValueError("invalid table alignment")
        if any(len(row.contents) != len(self.alignments) for row in self.contents):
            raise ValueError("table rows must match the column count")
