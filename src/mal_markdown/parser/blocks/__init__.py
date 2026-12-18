"""Compatibility exports for the shared parsing layer."""
from ..shared.blocks import (
    BlockDocument as BlockDocument,
    BlockParser as BlockParser,
    RawBlock as RawBlock,
    RawHeading as RawHeading,
    RawBlockQuote as RawBlockQuote,
    RawParagraph as RawParagraph,
    RawList as RawList,
    RawListItem as RawListItem,
    parse_blocks as parse_blocks,
    RawTable as RawTable,
    RawAlert as RawAlert,
    RawFootnoteDefinition as RawFootnoteDefinition,
)

__all__ = [
    'BlockDocument',
    'BlockParser',
    'RawBlock',
    'RawHeading',
    'RawBlockQuote',
    'RawParagraph',
    'RawList',
    'RawListItem',
    'parse_blocks',
    'RawTable', 'RawAlert', 'RawFootnoteDefinition',
]
