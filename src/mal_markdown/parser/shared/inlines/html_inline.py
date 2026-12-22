"""Raw inline HTML grammar, including multiline attributes, with no DOM parsing."""
import re

from ....shared.html_tags import TAG_NAME, ATTRIBUTE_NAME, ATTRIBUTE_VALUE
from ...context import ParseContext
from ...spec import features_for
from ...commonmark import policy as commonmark
from ...gfm import html as gfm_html
from ....nodes import HtmlInline
from .state import InlineState
from .whitespace import space as _space
from .scanner import InlineScanner

_NAME = re.compile(TAG_NAME)
_ATTR = re.compile(ATTRIBUTE_NAME)
_VALUE = re.compile(ATTRIBUTE_VALUE)


def _tag_end(text: str, start: int) -> int | None:
    closing = text.startswith('</', start)
    match = _NAME.match(text, start + (2 if closing else 1))
    if match is None:
        return None
    pos = match.end()
    if closing:
        pos = _space(text, pos)
        return pos + 1 if text.startswith('>', pos) else None
    while True:
        after = _space(text, pos)
        if text.startswith('>', after):
            return after + 1
        if text.startswith('/>', after):
            return after + 2
        if after == pos:
            return None
        attr = _ATTR.match(text, after)
        if attr is None:
            return None
        pos = attr.end()
        equals = _space(text, pos)
        if text.startswith('=', equals):
            value = _VALUE.match(text, _space(text, equals + 1))
            if value is None:
                return None
            pos = value.end()


def html_inline_end(
    scanner: InlineScanner, start: int, *, gfm: bool = False,
) -> int | None:
    """Return exclusive end of a single valid raw HTML token."""
    text = scanner.text
    if not text.startswith('<', start):
        return None
    if gfm and text.startswith('<!--', start):
        return gfm_html.comment_end(text, start)
    for short in ('<!-->', '<!--->'):
        if text.startswith(short, start):
            return start + len(short)
    for opening, closing in (('<!--', '-->'), ('<?', '?>'), ('<![CDATA[', ']]>')):
        if text.startswith(opening, start):
            end = scanner.find_terminator(closing, start + len(opening))
            return None if end < 0 else end + len(closing)
    if text.startswith('<!', start):
        declaration = gfm_html.DECLARATION if gfm else commonmark.DECLARATION
        if declaration.match(text, start) is None:
            return None
        end = scanner.find_terminator('>', start + 3)
        return None if end < 0 else end + 1
    return _tag_end(text, start)


class HtmlInlineRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if scanner.current != '<':
            return False
        start = scanner.position
        features = features_for(context.spec)
        gfm = features.legacy_gfm
        end = html_inline_end(scanner, start, gfm=gfm)
        if end is None:
            return False
        if state.syntax is not None:
            state.syntax.record('html', start, end)
        raw = scanner.text[start:end]
        flag = gfm_html.needs_filter(raw) if features.tagfilter else None
        state.emit(HtmlInline(raw, tagfilter=flag), end)
        return True
