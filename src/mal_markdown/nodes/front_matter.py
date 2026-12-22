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


def _pointer(path: tuple[str, ...]) -> str:
    return ''.join('/' + key.replace('~', '~0').replace('/', '~1') for key in path)



def pointer_parts(pointer: str) -> tuple[str, ...]:
    """Decode a canonical JSON Pointer, rejecting malformed escape sequences."""
    if pointer and not pointer.startswith('/'):
        raise ValueError('invalid non-finite number pointer')
    parts = tuple(key.replace('~1', '/').replace('~0', '~') for key in pointer.split('/')[1:])
    if _pointer(parts) != pointer:
        raise ValueError('invalid non-finite number pointer')
    return parts


def _null_at(data: YamlValue, parts: tuple[str, ...]) -> bool:
    value = data
    for key in parts:
        if isinstance(value, Mapping) and key in value:
            value = value[key]
        elif (isinstance(value, tuple) and key.isascii() and key.isdecimal()
              and len(key) <= 7 and str(int(key)) == key and int(key) < len(value)):
            value = value[int(key)]
        else:
            return False
    return value is None

def _number_name(value: float) -> str:
    return 'NaN' if value != value else ('Infinity' if value > 0 else '-Infinity')


def _key_text(key: object) -> str:
    if key is None:
        return 'null'
    if isinstance(key, bool):
        return 'true' if key else 'false'
    if isinstance(key, float):
        if not isfinite(key):
            return _number_name(key)
        if key.is_integer():
            return str(int(key))
        return str(key)
    if isinstance(key, (str, int)):
        return str(key)
    raise TypeError('unsupported YAML mapping key')


def _freeze_value(data: object, non_finite: dict[str, str] | None = None) -> YamlValue:
    # YAML aliases can share containers or even point back to an ancestor.
    # Bound the expanded tree, including repeated keys and scalar text.
    remaining = 1_000_000

    def charge(size: int) -> None:
        nonlocal remaining
        remaining -= size
        if remaining < 0:
            raise ValueError('front matter exceeds expansion limits')

    def visit(value: object, depth: int, path: tuple[str, ...] = ()) -> YamlValue:
        charge(1)
        if depth > MAX_DEPTH:
            raise ValueError('front matter exceeds expansion limits')
        if isinstance(value, Mapping):
            result: dict[str, YamlValue] = {}
            for key, child in value.items():
                if non_finite is not None:
                    key = _key_text(key)
                require_string(key, 'metadata key')
                charge(len(key))
                if key in result:
                    raise ValueError('metadata keys collide after string conversion')
                result[key] = visit(child, depth + 1,
                                    (*path, key) if non_finite is not None else ())
            return MappingProxyType(result)
        if isinstance(value, (list, tuple)):
            return tuple(visit(child, depth + 1,
                               (*path, str(i)) if non_finite is not None else ())
                         for i, child in enumerate(value))
        if isinstance(value, str):
            require_string(value, 'metadata value')
            charge(len(value))
        elif isinstance(value, float):
            if not isfinite(value):
                if non_finite is None:
                    raise ValueError('metadata numbers must be finite')
                # Charge the encoded path before allocating it. Large shared
                # aliases must not generate unbounded sidecar strings.
                charge(sum(len(key) + key.count('~') + key.count('/') + 1 for key in path))
                non_finite[_pointer(path)] = _number_name(value)
                return None
        elif isinstance(value, int):
            charge(len(str(value)))
        elif value is not None:
            raise TypeError('unsupported metadata value')
        return value

    return visit(data, 0)


@dataclass(frozen=True, slots=True)
class GitHubYamlFrontMatter(Node):
    """Normalized text between fences and the decoded, ordered metadata."""

    type: ClassVar[str] = 'github_yaml_front_matter'
    text: str
    data: Mapping[str, YamlValue] = field(hash=False)

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, 'text')
        frozen = _freeze_value(self.data)
        if not isinstance(frozen, Mapping):
            raise TypeError('front matter must be a mapping')
        object.__setattr__(self, 'data', frozen)


@dataclass(frozen=True, slots=True)
class VfmYamlFrontMatter(Node):
    """A VFM YAML document, including non-mapping roots and non-finite numbers.

    Non-finite values are null in data; non_finite records their JSON Pointers.
    This keeps the immutable AST JSON-compatible without confusing null and NaN.
    """

    type: ClassVar[str] = 'vfm_yaml_front_matter'
    text: str
    data: YamlValue = field(hash=False)
    non_finite: Mapping[str, str] = field(default_factory=dict, hash=False, kw_only=True)

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.text, 'text')
        numbers: dict[str, str] = {}
        frozen = _freeze_value(self.data, numbers)
        # Accept explicit sidecars for manually constructed immutable ASTs
        # and dataclasses.replace(), but never allow them to mask real values.
        if not isinstance(self.non_finite, Mapping):
            raise TypeError('non_finite must be a mapping')
        total = 0
        for pointer, name in self.non_finite.items():
            require_string(pointer, 'non-finite number pointer')
            if name not in ('Infinity', '-Infinity', 'NaN'):
                raise ValueError('invalid non-finite number name')
            total += len(pointer) + 1
            if total > 1_000_000:
                raise ValueError('front matter exceeds expansion limits')
            if not _null_at(frozen, pointer_parts(pointer)):
                raise ValueError('non-finite number pointer must identify null')
            if pointer in numbers and numbers[pointer] != name:
                raise ValueError('conflicting non-finite number names')
            numbers[pointer] = name
        object.__setattr__(self, 'data', frozen)
        object.__setattr__(self, 'non_finite', MappingProxyType(numbers))


# Backwards-compatible Python imports; JSON uses the canonical names.
YamlFrontMatter = GitHubYamlFrontMatter
VfmFrontMatter = VfmYamlFrontMatter
