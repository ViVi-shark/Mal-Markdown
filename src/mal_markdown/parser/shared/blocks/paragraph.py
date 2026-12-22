"""Paragraph accumulation; continuation indentation is not inline content."""

from ...context import ParseContext
from ...spec import MarkdownSpec
from ...gfm.tasks import task_marker
from .base import Continuation
from .model import RawParagraph
from .link_reference import extract_definitions
from .state import BlockState, Frame


def paragraph_raw(frame: Frame) -> str:
    return "\n".join(frame.lines).strip(" \t")


def _consume(state: BlockState, context: ParseContext) -> None:
    if context._syntax is not None:
        line = state.line
        context._syntax.content_starts[line.line.start] = context._syntax.content_start(line)
    state.consume(state.line.content)


class ParagraphRule:
    def try_start(self, state: BlockState, context: ParseContext) -> bool:
        if state.line.blank:
            return False
        state.begin(self, state.new_frame(), context)
        _consume(state, context)
        return True

    def try_continue(self, state: BlockState, frame: Frame, context: ParseContext) -> Continuation:
        if state.line.blank:
            return Continuation.NO_MATCH
        _consume(state, context)
        return Continuation.CONTINUE

    def finalize(self, state: BlockState, frame: Frame, context: ParseContext) -> None:
        strip_definitions(frame, context)
        if frame.lines:
            skipped = trim = 0
            if state.task_item is not None and not state.blocks:
                # Inspect before trimming: whitespace can follow an empty task.
                text = "\n".join(frame.lines)
                state.task_item.checked, body = task_marker(text)
                if state.task_item.checked is not None and context._syntax is not None:
                    fragment = context._syntax.line_map(frame.lines, frame.line_starts)
                    kind = 'task.checked' if state.task_item.checked else 'task.unchecked'
                    fragment.record(kind, 0, 3)
                trim = len(text) - len(body)
                skipped = text.count('\n', 0, trim)
                raw = (body.lstrip(" \t") if context.spec == MarkdownSpec.VFM
                       else body.strip(" \t"))
            else:
                raw = ("\n".join(frame.lines).lstrip(" \t") if context.spec == MarkdownSpec.VFM
                       else paragraph_raw(frame))
            if context._syntax is not None:
                context._syntax.paragraph(frame.start, frame.lines, frame.line_starts, raw, trim)
            state.blocks.append(RawParagraph(raw, frame.span, skipped))


def strip_definitions(frame: Frame, context: ParseContext) -> None:
    count = extract_definitions(frame, context)
    if count:
        del frame.lines[:count]
        del frame.line_starts[:count]
        if frame.line_starts:
            frame.start = frame.line_starts[0]
