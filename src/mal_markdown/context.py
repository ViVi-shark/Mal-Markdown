"""Compatibility exports; new code should use mal_markdown.parser.context."""
from .parser.context import (
    ParseContext as ParseContext,
)

__all__ = [
    'ParseContext',
]
