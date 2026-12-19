"""GitHub-only inline rules for math and references to defined footnotes."""
from ...nodes import FootnoteReference, InlineMath
from ..context import ParseContext
from ..shared.common.references import normalize_label
from ..shared.inlines.state import InlineState
from .footnotes import REFERENCE
from .math import _escaped


class InlineMathRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        start, text = scanner.position, scanner.text
        if scanner.current != '$':
            return False
        if text.startswith('$$', start):
            state.add_text('$$', start + 2)
            return True
        quoted = text.startswith('$`', start)
        opening = start + (2 if quoted else 1)
        marker = '`$' if quoted else '$'
        end = scanner.find_terminator(marker, opening)
        while end >= 0 and _escaped(text, end):
            end = scanner.find_terminator(marker, end + len(marker))
        if end <= opening or '\n' in text[opening:end]:
            return False
        if not quoted:
            # Do not consume dollar amounts or a literal dollar inside a span.
            if text.startswith('</span>', opening) or text[end + 1:end + 2].isdigit():
                return False
            if text[opening].isspace() and start and text[start - 1].isalnum():
                return False
            if (text[opening].isdigit() and text[end - 1].isspace()
                    and text[end + 1:end + 2].isalnum()):
                return False
        if (syntax := state.syntax) is not None:
            syntax.record('math', start, opening, 'marker')
            syntax.record('math.inline', opening, end)
            syntax.record('math', end, end + len(marker), 'marker')
        state.emit(InlineMath(text[opening:end]), end + len(marker))
        return True


class FootnoteRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        match = REFERENCE.match(scanner.text, scanner.position)
        if not match:
            return False
        label = context.footnotes.get(normalize_label(match[1]))
        if label is None:
            return False
        if (syntax := state.syntax) is not None:
            syntax.record('footnote', match.start(), match.start() + 2, 'marker')
            syntax.record('footnote.reference', match.start(1), match.end(1))
            syntax.record('footnote', match.end() - 1, match.end(), 'marker')
        state.emit(FootnoteReference(label), match.end())
        return True
