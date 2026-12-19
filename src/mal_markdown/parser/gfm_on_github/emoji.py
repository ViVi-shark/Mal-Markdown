"""Keep a recognized alias, including names with no Unicode equivalent."""
import re

from ...nodes import Emoji
from ..context import ParseContext
from ..shared.inlines.state import InlineState

_SHORTCODE = re.compile(r':([-+_a-z0-9]+):')


class EmojiRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        match = _SHORTCODE.match(scanner.text, scanner.position)
        if match is None:
            return False
        from .emoji_names import NAMES

        if match[1] not in NAMES:
            return False
        if state.syntax is not None:
            state.syntax.record('emoji', match.start(), match.end())
        state.emit(Emoji(match[1]), match.end())
        return True
