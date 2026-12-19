"""CommonMark URI/email autolinks, without URL validation or HTML encoding."""
import re

from ...context import ParseContext
from ....nodes import Link, Text
from .state import InlineState

_URI = re.compile(r'<([A-Za-z][A-Za-z0-9+.-]{1,31}:[^\x00-\x20\x7f<>]*)>')
_DOMAIN_LABEL = r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?'
_EMAIL = re.compile(r"<([A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@" + _DOMAIN_LABEL
                    + r'(?:\.' + _DOMAIN_LABEL + r')*)>')


class AutolinkRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if scanner.current != '<':
            return False
        match = _URI.match(scanner.text, scanner.position)
        prefix = ''
        if match is None:
            match = _EMAIL.match(scanner.text, scanner.position)
            prefix = 'mailto:'
        if match is None:
            return False
        if (syntax := state.syntax) is not None:
            syntax.record('link', match.start(), match.start(1), 'marker')
            syntax.record('link.destination', match.start(1), match.end(1))
            syntax.record('link', match.end(1), match.end(), 'marker')
        label = match[1]
        state.emit(Link(contents=(Text(label),), destination=prefix + label), match.end())
        return True
