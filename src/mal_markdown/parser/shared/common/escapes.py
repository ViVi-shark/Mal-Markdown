"""One-pass decoding for info strings and later link destinations/titles."""

import re
import string

from .entities import ENTITY_PATTERN, decode_entity

_TOKEN = re.compile(r"\\[" + re.escape(string.punctuation) + r"]|" + ENTITY_PATTERN)


def decode_escapes_and_entities(text: str) -> str:
    """Only ASCII punctuation can be escaped; escaped ampersands stay literal."""
    return _TOKEN.sub(lambda m: m[0][1:] if m[0].startswith("\\") else decode_entity(m[0]), text)
