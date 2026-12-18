"""Compatibility exports for the shared parsing layer."""
from ..shared.inlines import (
    InlineParser as InlineParser,
    parse_inlines as parse_inlines,
)

__all__ = [
    'InlineParser',
    'parse_inlines',
]
