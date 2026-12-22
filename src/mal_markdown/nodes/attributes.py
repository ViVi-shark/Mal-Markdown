"""Immutable extension attributes, shared by VFM-capable AST nodes."""
from collections.abc import Mapping
from types import MappingProxyType

from .base import Node, require_string


def freeze_attributes(node: Node, name: str = 'attributes') -> None:
    value = getattr(node, name)
    if not isinstance(value, Mapping):
        raise TypeError(f'{name} must be a mapping')
    for key, item in value.items():
        require_string(key, 'attribute name')
        require_string(item, 'attribute value')
        if not key:
            raise ValueError('attribute name must not be empty')
    object.__setattr__(node, name, MappingProxyType(dict(value)))
