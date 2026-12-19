"""Thematic breaks: three or more identical markers, with optional spaces/tabs."""

from ...context import ParseContext
from ....nodes import ThematicBreak
from ...source import LineScanner
from .base import Continuation
from .state import BlockState, Frame


def is_thematic_break(line: LineScanner) -> bool:
    return (line.indent < 4 and line.first in ('*', '-', '_')
            and line.thematic_suffix())


class ThematicBreakRule:
    def try_start(self, state: BlockState, context: ParseContext) -> bool:
        if not is_thematic_break(state.line):
            return False
        if (syntax := context._syntax) is not None:
            start = syntax.content_start(state.line)
            syntax.marker('thematic_break', start, start + len(state.line.content.rstrip(' \t')))
        state.emit(ThematicBreak(source=state.line_span), context)
        return True

    def try_continue(self, state: BlockState, frame: Frame, context: ParseContext) -> Continuation:
        return Continuation.NO_MATCH

    def finalize(self, state: BlockState, frame: Frame, context: ParseContext) -> None:
        raise AssertionError("thematic breaks do not open frames")
