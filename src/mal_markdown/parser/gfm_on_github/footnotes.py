"""Footnote identifiers share document scope, independently of ordinary links."""
import re

from ..source import LineScanner

# cmark-gfm's _scan_footnote_definition excludes specific ASCII characters.
# Unicode spaces such as U+3000 are part of the label.
_DEFINITION = re.compile(r'\[\^([^\] \t\r\n\x00]+)\]:')
# Inline brackets can nest. Leave an inner opener to the bracket parser.
# Only the reference can have padding around the lookup key.
REFERENCE = re.compile(r'\[\^[ \t]*([^\[\] \t\r\n\x00]+)[ \t]*\]')


def definition(line: LineScanner) -> re.Match[str] | None:
    if line.indent >= 4 or line.first != '[':
        return None
    return _DEFINITION.match(line.content)
