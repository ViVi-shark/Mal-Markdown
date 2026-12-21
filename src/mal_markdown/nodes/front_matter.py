"""Immutable, JSON-compatible YAML metadata for a single document."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType
from typing import ClassVar, TypeAlias

from .base import Node, require_string

YamlValue: TypeAlias = (
    'str | int | float | bool | None | tuple[YamlValue, ...] | Mapping[str, YamlValue]'
)
MAX_DEPTH = 64


def _freeze(data: Mapping[str, object]) -> Mapping[str, YamlValue]:
    # YAML aliases can share containers or even point back to an ancestor.
    # Bound the expanded tree, including repeated keys and scalar text.
    remaining = 1_000_000

    def charge(size: int) -> None:
        nonlocal remaining
        remaining -= size
        if remaining < 0:
            raise ValueError('front matter exceeds expansion limits')

    def visit(value: object, depth: int) -> YamlValue:
        charge(1)
        if depth > MAX_DEPTH:
            raise ValueError('front matter exceeds expansion limits')
        if isinstance(value, Mapping):
            result: dict[str, YamlValue] = {}
            for key, child in value.items():
                require_string(key, 'metadata key')
                charge(len(key))
                result[key] = visit(child, depth + 1)
            return MappingProxyType(result)
        if isinstance(value, (list, tuple)):
            return tuple(visit(child, depth + 1) for child in value)
        if isinstance(value, str):
            require_string(value, 'metadata value')
            charge(len(value))
        elif isinstance(value, float):
            if not isfinite(value):
                raise ValueError('metadata numbers must be finite')
        elif isinstance(value, int):
            charge(len(str(value)))
        elif value is not None:
            raise TypeError('unsupported metadata value')
        return value

    frozen = visit(data, 0)
    if not isinstance(frozen, Mapping):
        raise TypeError('front matter must be a mapping')
    return frozen


@dataclass(frozen=True, slots=True)
class YamlFrontMatter(Node):
    """Normalized text between fences and the decoded, ordered metadata."""

    type: ClassVar[str] = 'yaml_front_matter'
    text: str
    data: Mapping[str, YamlValue] = field(hash=False)

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, 'text')
        object.__setattr__(self, 'data', _freeze(self.data))
