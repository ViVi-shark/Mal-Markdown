"""Common AST primitives and structural validation."""

import re
from dataclasses import dataclass, field
from typing import ClassVar, TypeVar


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """Half-open Unicode code-point offsets in the normalized input."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if type(self.start) is not int or type(self.end) is not int:
            raise TypeError("source offsets must be integers")
        if not 0 <= self.start <= self.end:
            raise ValueError("source offsets must satisfy 0 <= start <= end")


@dataclass(frozen=True, slots=True, kw_only=True)
class Node:
    """Base for semantic nodes; source metadata is excluded from equality."""

    type: ClassVar[str | None] = None
    source: SourceSpan | None = field(default=None, compare=False, repr=False)
    line: int | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if self.line is not None:
            if type(self.line) is not int:
                raise TypeError("line must be an integer or None")
            if self.line < 1:
                raise ValueError("line must be positive")
        if self.type is None:
            raise TypeError(f"{self.__class__.__name__} is an abstract node")
        if self.source is not None and not isinstance(self.source, SourceSpan):
            raise TypeError("source must be a SourceSpan or None")


@dataclass(frozen=True, slots=True)
class BlockNode(Node):
    """Base for ordinary blocks (not list items)."""


@dataclass(frozen=True, slots=True)
class InlineNode(Node):
    """Base for inline elements."""


T = TypeVar("T", bound=Node)


def children_tuple(value: tuple[T, ...] | list[T], expected: type[T]) -> tuple[T, ...]:
    """Copy a child sequence and reject nodes from the wrong category."""
    if not isinstance(value, (list, tuple)):
        raise TypeError("contents must be a list or tuple of nodes")
    result = tuple(value)
    if any(not isinstance(child, expected) for child in result):
        raise TypeError(f"contents must contain only {expected.__name__} nodes")
    return result


_SURROGATE = re.compile(r"[\ud800-\udfff]")


def require_string(value: object, name: str) -> None:
    """Require Unicode scalar values without modifying semantic text."""
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.isascii():
        match = _SURROGATE.search(value)
        if match is not None:
            raise ValueError(f"{name} contains a surrogate at index {match.start()}")


def require_optional_string(value: object, name: str) -> None:
    if value is not None:
        require_string(value, name)
