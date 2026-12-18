"""GFM 0.29 baseline differences from CommonMark 0.31.2."""
import re
import string
import unicodedata

RAW_NAMES = 'pre|script|style'
EXTRA_BLOCK = 'source'
BLOCK_DECLARATION = re.compile(r'<![A-Z]')


def punctuation(character: str) -> bool:
    return bool(character) and (
        character in string.punctuation or unicodedata.category(character).startswith('P')
    )
