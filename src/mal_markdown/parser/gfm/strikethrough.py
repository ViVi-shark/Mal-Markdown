"""GFM 6.5. One or two tildes must pair with a run of the same length."""
from ..context import ParseContext
from ..spec import features_for
from ..shared.inlines.delimiter import Delimiter
from ..shared.inlines.sequence import DelimiterRun
from ..shared.inlines.emphasis import is_whitespace
from ..shared.inlines.emphasis import emit_run
from ..shared.inlines.state import InlineState


class StrikethroughRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        if state.scanner.current != '~':
            return False
        if features_for(context.spec).vfm_rules:
            self._vfm_run(state)
        else:
            emit_run(state, context, '~', limit=2)
        return True


    @staticmethod
    def _vfm_run(state: InlineState) -> None:
        """Use two tildes from the beginning of a run; leave excess literal."""
        scanner = state.scanner
        text, start = scanner.text, scanner.position
        end = start + 1
        while end < len(text) and text[end] == '~':
            end += 1
        can_open = end - start >= 2 and not is_whitespace(text[start+2:start+3])
        can_close = end - start >= 2 and not is_whitespace(text[start-1:start] if start else '')
        if can_open or can_close:
            token = state.emit(DelimiterRun('~', 2), start + 2)
            state.delimiters.push(Delimiter(token, start, '~', 2, can_open, can_close, 2))
            if end > start + 2:
                state.add_text(text[start+2:end], end)
        else:
            state.add_text(text[start:end], end)
