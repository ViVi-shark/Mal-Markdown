"""Compatibility exports; new code should use mal_markdown.parser.blocks."""
from .parser.blocks import (
    BlockDocument as BlockDocument,
    BlockParser as BlockParser,
    RawBlock as RawBlock,
    RawBlockQuote as RawBlockQuote,
    RawHeading as RawHeading,
    RawList as RawList,
    RawListItem as RawListItem,
    RawParagraph as RawParagraph,
    parse_blocks as parse_blocks,
)

__all__ = [
    'BlockDocument',
    'BlockParser',
    'RawBlock',
    'RawBlockQuote',
    'RawHeading',
    'RawList',
    'RawListItem',
    'RawParagraph',
    'parse_blocks',
]
