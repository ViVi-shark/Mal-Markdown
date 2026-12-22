"""VFM inline notes and references."""
from ....nodes import FootnoteReference, InlineFootnote
from ..._syntax import FragmentView
from ...context import ParseContext
from ...vfm.footnotes import REFERENCE
from .link import scan_inline_target
from .state import InlineState


class VfmFootnoteReferenceRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if (not scanner.text.startswith('[^', scanner.position)
                or scanner.last_closing_bracket < scanner.position + 2):
            return False
        match = REFERENCE.match(scanner.text, scanner.position)
        if match is None:
            return False
        # A direct Markdown link takes precedence in remark-parse 8.
        if scan_inline_target(scanner, match.end()) is not None:
            return False
        if (syntax := state.syntax) is not None:
            syntax.record('footnote', match.start(), match.start(1), 'marker')
            syntax.record('footnote.reference', match.start(1), match.end(1))
            syntax.record('footnote', match.end(1), match.end(), 'marker')
        # Undefined calls are still semantic reference nodes in VFM.
        state.emit(FootnoteReference(match[1]), match.end())
        return True


class VfmInlineFootnoteRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        start = scanner.position
        if not state.allow_inline_footnotes or not scanner.text.startswith('^[', start):
            return False
        end = scanner.inline_note_end(start)
        if end is None:
            return False
        syntax = state.syntax
        if syntax is not None:
            syntax.record('footnote', start, start + 2, 'marker')
            syntax.record('footnote.inline', start + 2, end)
            syntax.record('footnote', end, end + 1, 'marker')
        assert state.nested_parse is not None
        contents = state.nested_parse(scanner.text[start + 2:end], context, scanner.line,
                                     FragmentView(syntax, start + 2) if syntax else None)
        state.emit(InlineFootnote(contents), end + 1)
        return True
