"""CommonMark entity recognition (not HTML's permissive unescape rules)."""

import re
from html.entities import html5

ENTITY_PATTERN = r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]*);"
ENTITY_RE = re.compile(ENTITY_PATTERN)


def decode_entity(token: str) -> str:
    """Decode a complete valid reference; leave unrecognized tokens unchanged."""
    if ENTITY_RE.fullmatch(token) is None:
        return token
    if not token.startswith("&#"):
        return html5.get(token[1:], token)
    digits = token[2:-1]
    value = int(digits[1:], 16) if digits[0] in "xX" else int(digits)
    if value == 0 or value > 0x10FFFF or 0xD800 <= value <= 0xDFFF:
        return "\ufffd"
    return chr(value)
