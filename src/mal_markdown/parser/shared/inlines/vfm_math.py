"""VFM $ and $$ expressions, including display style within a paragraph."""
from ....nodes import DisplayMath, InlineMath
from ...context import ParseContext
from .state import InlineState


class VfmMathRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if (scanner.current != '$' or not context._vfm_math_enabled
                or state.brackets.peek() is not None):
            return False
        start = scanner.position
        result = scanner.vfm_math_bounds()
        if result is None:
            return False
        size, end = result
        begin = start + size
        if (syntax := state.syntax) is not None:
            syntax.record('math', start, begin, 'marker')
            syntax.record('math.display' if size == 2 else 'math.inline', begin, end)
            syntax.record('math', end, end + size, 'marker')
        text = scanner.text[begin:end]
        state.emit(DisplayMath(text) if size == 2 else InlineMath(text), end + size)
        return True
