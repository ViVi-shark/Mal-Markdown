"""CommonMark 0.31.2 choices where the published GFM grammar differs."""
import re
import unicodedata

RAW_NAMES = 'pre|script|style|textarea'
EXTRA_BLOCK = 'search'
BLOCK_DECLARATION = re.compile(r'<![A-Za-z]')
DECLARATION = BLOCK_DECLARATION


def punctuation(character: str) -> bool:
    return bool(character) and unicodedata.category(character)[0] in 'PS'
