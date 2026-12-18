"""Compatibility exports; new code should use mal_markdown.parser.inlines."""
from .parser.inlines import (
    InlineParser as InlineParser,
    parse_inlines as parse_inlines,
)

__all__ = [
    'InlineParser',
    'parse_inlines',
]
