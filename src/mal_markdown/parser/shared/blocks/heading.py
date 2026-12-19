"""ATX and Setext heading rules; Setext reclassifies an open paragraph."""

import re

from ..._syntax import Segment
from ...context import ParseContext
from ....nodes import SourceSpan
from ...source import LineScanner
from .base import Continuation
from .model import RawHeading
from .paragraph import paragraph_raw, strip_definitions
from .state import BlockState, Frame

_ATX = re.compile(r"(#{1,6})(?=[ \t]|$)(.*)")
_SETEXT = re.compile(r"(=+|-+)[ \t]*")


def atx_match(line: LineScanner) -> re.Match[str] | None:
    return _ATX.fullmatch(line.content) if line.indent < 4 else None


class AtxHeadingRule:
    def try_start(self, state: BlockState, context: ParseContext) -> bool:
        match = atx_match(state.line)
        if match is None:
            return False
        level = len(match[1])
        body = match[2].rstrip(" \t")
        without_hashes = body.rstrip("#")
        closing = without_hashes != body and without_hashes.endswith((" ", "\t"))
        title = without_hashes if closing else body
        raw = title.strip(" \t")
        if (syntax := context._syntax) is not None:
            start = syntax.content_start(state.line)
            content = start + level
            syntax.marker('heading', start, content)
            if closing:
                syntax.marker('heading', content + len(title), content + len(body))
            content += len(title) - len(title.lstrip(" \t"))
            fragment = syntax.bind(state.line.line.start, (Segment(0, len(raw), content),), raw)
            fragment.record(f'heading.{level}', 0, len(raw))
        state.emit(RawHeading(raw, level, state.line_span), context)
        return True

    def try_continue(self, state: BlockState, frame: Frame, context: ParseContext) -> Continuation:
        return Continuation.NO_MATCH

    def finalize(self, state: BlockState, frame: Frame, context: ParseContext) -> None:
        raise AssertionError("ATX headings do not open frames")


def try_setext(state: BlockState, context: ParseContext) -> bool:
    """Called by dispatcher only with a currently open paragraph."""
    if state.line.indent >= 4:
        return False
    match = _SETEXT.fullmatch(state.line.content)
    if match is None:
        return False
    frame = state.frame
    assert frame is not None
    strip_definitions(frame, context)
    if not frame.lines:
        state.frame = state.rule = None
        return False
    raw = paragraph_raw(frame)
    level = 1 if match[1][0] == "=" else 2
    if (syntax := context._syntax) is not None:
        start = syntax.content_start(state.line)
        syntax.marker('heading', start, start + len(match[1]))
        fragment = syntax.paragraph(frame.start, frame.lines, frame.line_starts, raw)
        fragment.record(f'heading.{level}', 0, len(raw))
    state.blocks.append(RawHeading(raw, level, SourceSpan(frame.start, state.line.line.end)))
    state.frame = state.rule = None
    state.advance()
    return True
