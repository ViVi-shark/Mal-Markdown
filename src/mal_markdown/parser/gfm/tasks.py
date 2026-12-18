"""Task markers are recognized only in the first paragraph of a list item."""
import re

_MARKER = re.compile(r' *\[([xX\s])\]\s+')


def task_marker(text: str) -> tuple[bool | None, str]:
    match = _MARKER.match(text)
    if match is None:
        return None, text
    return match[1] in 'xX', text[match.end():]
