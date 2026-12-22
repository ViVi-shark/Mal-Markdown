"""VFM's remark-footnotes grammar, independent of the GitHub profile."""
import re

from ..source import LineScanner

_DEFINITION = re.compile(r'\[\^([^\] \t\r\n\x00]+)\]:')
REFERENCE = re.compile(r'\[\^([^\] \t\r\n\x00]+)\]')


def definition(line: LineScanner) -> re.Match[str] | None:
    if line.indent >= 4 or line.first != '[':
        return None
    return _DEFINITION.match(line.content)
