"""Literal fallback and one-pass escape/entity recognition."""
import re
import string

from ..common.entities import ENTITY_RE, decode_entity
from ...context import ParseContext
from .state import InlineState


class EscapeRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        pos = scanner.position
        following = scanner.text[pos + 1:pos + 2]
        if scanner.current != '\\' or not following or following not in string.punctuation:
            return False
        if state.syntax is not None:
            state.syntax.record('escape', pos, pos + 2)
        state.add_text(following, pos + 2)
        return True


class EntityRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if scanner.current != '&':
            return False
        match = ENTITY_RE.match(scanner.text, scanner.position)
        if match is None:
            return False
        if state.syntax is not None:
            state.syntax.record('entity', match.start(), match.end())
        state.add_text(decode_entity(match[0]), match.end())
        return True


# Stop at characters that may start other inline rules.
_PLAIN = re.compile(r'[^\\&`< \t\n*_[\]!]+')


class TextRule:
    def __init__(self, plain: re.Pattern[str] = _PLAIN) -> None:
        self.plain = plain

    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if scanner.done:
            return False
        match = self.plain.match(scanner.text, scanner.position)
        end = match.end() if match else scanner.position + 1
        state.add_text(scanner.text[scanner.position:end], end)
        return True
