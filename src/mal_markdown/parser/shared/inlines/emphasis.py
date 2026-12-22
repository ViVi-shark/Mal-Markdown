"""CommonMark Unicode flanking rules for asterisk/underscore runs."""
import unicodedata

from ...context import ParseContext
from ...spec import MarkdownSpec, features_for
from ...commonmark import policy as commonmark
from ...gfm import policy as gfm
from .delimiter import Delimiter
from .sequence import DelimiterRun
from .state import InlineState


def is_whitespace(character: str) -> bool:
    return not character or character in '\t\n\f\r' or unicodedata.category(character) == 'Zs'


def is_punctuation(character: str) -> bool:
    return commonmark.punctuation(character)


def flanking(
    marker: str, before: str, after: str, *, spec: str = MarkdownSpec.COMMONMARK,
) -> tuple[bool, bool]:
    bw, aw = is_whitespace(before), is_whitespace(after)
    features = features_for(spec)
    punctuation = gfm.punctuation if features.legacy_gfm else is_punctuation
    bp, ap = punctuation(before), punctuation(after)
    left = not aw and (not ap or bw or bp)
    right = not bw and (not bp or aw or ap)
    if marker == '_' and features.vfm_rules:
        # remark uses ASCII word boundaries for intraword underscore emphasis.
        return (not aw and not (before.isascii() and before.isalnum()),
                not bw and not (after.isascii() and after.isalnum()))
    if marker == '_':
        return left and (not right or bp), right and (not left or ap)
    return left, right


class EmphasisRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        marker = scanner.current
        if marker not in ('*', '_'):
            return False
        emit_run(state, context, marker)
        return True


def emit_run(
    state: InlineState, context: ParseContext, marker: str, *, limit: int | None = None,
) -> None:
    scanner = state.scanner
    text, start = scanner.text, scanner.position
    end = start + 1
    while end < len(text) and text[end] == marker:
        end += 1
    can_open, can_close = flanking(
        marker, text[start-1:start] if start else '', text[end:end+1], spec=context.spec,
    )
    if (can_open or can_close) and (limit is None or end - start <= limit):
        length = end - start
        token = state.emit(DelimiterRun(marker, length), end)
        state.delimiters.push(Delimiter(
            token, start, marker, length, can_open, can_close, length,
        ))
    else:
        state.add_text(text[start:end], end)
