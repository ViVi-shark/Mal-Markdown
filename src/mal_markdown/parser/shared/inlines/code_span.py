"""Equal-length backtick delimiters and CommonMark code-span normalization."""
from ...context import ParseContext
from ....nodes import CodeSpan
from .state import InlineState


class CodeSpanRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if scanner.current != '`':
            return False
        start = scanner.position
        text = scanner.text
        end = start + 1
        while end < len(text) and text[end] == '`':
            end += 1
        length = end - start
        closing = scanner.closing_ticks(length, end)
        if closing is None:
            # Consume the whole unmatched run, not just its first character.
            state.add_text(text[start:end], end)
            return True
        literal = text[end:closing].replace('\n', ' ')
        if literal.startswith(' ') and literal.endswith(' ') and literal.strip(' '):
            literal = literal[1:-1]
        if state.syntax is not None:
            state.syntax.record('code', start, end, 'marker')
            state.syntax.record('code.inline', end, closing)
            state.syntax.record('code', closing, closing + length, 'marker')
        state.emit(CodeSpan(literal), closing + length)
        return True
