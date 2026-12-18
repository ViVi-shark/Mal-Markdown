"""GFM 6.5. One or two tildes must pair with a run of the same length."""
from ..context import ParseContext
from ..shared.inlines.emphasis import emit_run
from ..shared.inlines.state import InlineState


class StrikethroughRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        if state.scanner.current != '~':
            return False
        emit_run(state, context, '~', limit=2)
        return True
