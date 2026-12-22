"""CommonMark HTML block start/end conditions (all seven types)."""

import re
from dataclasses import dataclass

from ..common.html_tags import COMPLETE_TAG_LINE
from ...context import ParseContext
from ...spec import MarkdownSpec, features_for
from ...commonmark import policy as commonmark
from ...gfm import policy as gfm
from ...gfm.html import needs_filter
from ....nodes import HtmlBlock
from .base import Continuation
from .state import BlockState, Frame

_BLOCK_NAMES = (
    "address article aside base basefont blockquote body caption center "
    "col colgroup dd details dialog dir div dl dt fieldset figcaption "
    "figure footer form frame frameset h1 h2 h3 h4 h5 h6 head header hr "
    "html iframe legend li link main menu menuitem nav noframes ol "
    "optgroup option p param section summary table tbody td tfoot "
    "th thead title tr track ul"
).split()
_FLAGS = re.IGNORECASE | re.ASCII


def _patterns(raw: str, extra: str) -> tuple[re.Pattern[str], ...]:
    names = '|'.join([*_BLOCK_NAMES, extra])
    return (
        re.compile(rf"<(?:{raw})(?=[ \t>]|$)", _FLAGS),
        re.compile(rf"</(?:{raw})>", _FLAGS),
        re.compile(rf"</?(?:{names})(?=[ \t>]|/>|$)", _FLAGS),
        re.compile(rf"<(?:{raw})(?=[ \t/>]|$)", _FLAGS),
    )


_PATTERNS = {
    False: _patterns(commonmark.RAW_NAMES, commonmark.EXTRA_BLOCK),
    True: _patterns(gfm.RAW_NAMES, gfm.EXTRA_BLOCK),
}
# remark-parse's block-elements list and raw-text rules in VFM 2.7.2.
_VFM_PATTERNS = _patterns('pre|script|style', 'hgroup|meta|pre|source')


def _html_patterns(spec: str) -> tuple[re.Pattern[str], ...]:
    if features_for(spec).vfm_rules:
        return _VFM_PATTERNS
    return _PATTERNS[features_for(spec).legacy_gfm]


def html_block_type(content: str, spec: str = MarkdownSpec.COMMONMARK) -> int | None:
    """Classify a line after indentation; ordering is normative."""
    if not content.startswith("<"):
        return None
    start, _, block, excluded = _html_patterns(spec)
    if start.match(content):
        return 1
    if content.startswith("<!--"):
        return 2
    if content.startswith("<?"):
        return 3
    policy = gfm if features_for(spec).legacy_gfm else commonmark
    if policy.BLOCK_DECLARATION.match(content):
        return 4
    if content.startswith("<![CDATA["):
        return 5
    if block.match(content):
        return 6
    if not excluded.match(content) and COMPLETE_TAG_LINE.fullmatch(content):
        return 7
    return None


def ends_on_line(kind: int, text: str, spec: str = MarkdownSpec.COMMONMARK) -> bool:
    if kind == 1:
        return _html_patterns(spec)[1].search(text) is not None
    delimiter = {2: "-->", 3: "?>", 4: ">", 5: "]]>"}.get(kind)
    return delimiter is not None and delimiter in text


@dataclass(slots=True)
class HtmlFrame(Frame):
    kind: int = 0


class HtmlBlockRule:
    def try_start(self, state: BlockState, context: ParseContext) -> bool:
        line = state.line
        if line.indent >= 4:
            return False
        kind = html_block_type(line.content, context.spec)
        if kind is None or (kind == 7 and state.frame is not None):
            return False
        frame = HtmlFrame(line.line.start, line.line.start, kind=kind)
        state.begin(self, frame, context)
        if context._syntax is not None:
            context._syntax.literal('html', line)
        state.consume(line.line.text + "\n")
        if ends_on_line(kind, line.line.text, context.spec):
            state.close(context)
        return True

    def try_continue(self, state: BlockState, frame: Frame, context: ParseContext) -> Continuation:
        assert isinstance(frame, HtmlFrame)
        line = state.line
        if frame.kind in (6, 7) and line.blank:
            return Continuation.NO_MATCH
        if context._syntax is not None:
            context._syntax.literal('html', line)
        state.consume(line.line.text + "\n")
        if ends_on_line(frame.kind, line.line.text, context.spec):
            return Continuation.CLOSE_CONSUMED
        return Continuation.CONTINUE

    def finalize(self, state: BlockState, frame: Frame, context: ParseContext) -> None:
        text = "".join(frame.lines)
        flag = needs_filter(text) if features_for(context.spec).tagfilter else None
        state.blocks.append(HtmlBlock(text=text, source=frame.span, tagfilter=flag))
