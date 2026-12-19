"""Physical line breaks, distinguished from decoded entity characters."""
import re

from ...context import ParseContext
from ....nodes import HardBreak, SoftBreak
from .state import InlineState

_HORIZONTAL = re.compile(r'[ \t]*')


class LineBreakRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        text, start = scanner.text, scanner.position
        if text.startswith('\\\n', start):
            newline = start + 1
            hard = True
        elif scanner.current in (' ', '\t', '\n'):
            match = _HORIZONTAL.match(text, start)
            assert match is not None
            newline = match.end()
            if not text.startswith('\n', newline):
                # A whitespace run not followed by LF is ordinary text.
                if newline > start:
                    state.add_text(text[start:newline], newline)
                    return True
                return False
            hard = text[start:newline].endswith('  ')
        else:
            return False
        if hard and state.syntax is not None:
            state.syntax.record('hard_break', start, newline, 'marker')
        after = _HORIZONTAL.match(text, newline + 1)
        assert after is not None
        state.emit(HardBreak() if hard else SoftBreak(), after.end())
        return True
