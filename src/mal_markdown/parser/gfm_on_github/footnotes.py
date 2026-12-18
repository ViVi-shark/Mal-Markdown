"""Footnote identifiers share document scope, independently of ordinary links."""
import re

from ..source import LineScanner

_LABEL = r'\[\^([^\[\]\s]+)\]'
REFERENCE = re.compile(_LABEL)
_DEFINITION = re.compile(_LABEL + r':')


def definition(line: LineScanner) -> re.Match[str] | None:
    if line.indent >= 4 or line.first != '[':
        return None
    return _DEFINITION.match(line.content)
