"""Optional horizontal whitespace and at most one line ending."""
import re

_SPACE = re.compile(r'[ \t]*(?:\n[ \t]*)?')


def space(text: str, start: int) -> int:
    match = _SPACE.match(text, start)
    assert match is not None
    return match.end()
