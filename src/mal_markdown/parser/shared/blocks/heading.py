"""ATX and Setext heading rules; Setext reclassifies an open paragraph."""

import re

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
        raw = match[2].rstrip(" \t")
        without_hashes = raw.rstrip("#")
        if without_hashes != raw and without_hashes.endswith((" ", "\t")):
            raw = without_hashes
        raw = raw.strip(" \t")
        state.emit(RawHeading(raw, len(match[1]), state.line_span), context)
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
    state.blocks.append(RawHeading(paragraph_raw(frame), 1 if match[1][0] == "=" else 2,
                                   SourceSpan(frame.start, state.line.line.end)))
    state.frame = state.rule = None
    state.advance()
    return True
