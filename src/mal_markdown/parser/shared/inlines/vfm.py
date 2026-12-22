"""VFM ruby and attributes attached to eligible inline constructs."""
from dataclasses import replace

from ....nodes import (
    CodeSpan, Emphasis, FootnoteReference, Image, Link, Ruby, Strikethrough, StrongEmphasis,
)
from ..._syntax import FragmentView
from ...context import ParseContext
from ...vfm.attributes import parse_attributes
from .sequence import DelimiterRun, PendingAttributes
from .state import InlineState

class AttributeRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if scanner.current != '{' or state._text:
            return False
        previous = state.sequence.tail.previous
        assert previous is not None
        node = previous.node
        if not isinstance(node, (CodeSpan, Emphasis, Image, Link, Strikethrough,
                                 StrongEmphasis, FootnoteReference, DelimiterRun)):
            return False
        start = scanner.position
        parsed = parse_attributes(scanner.text, start)
        if parsed is None:
            return False
        attrs, end = parsed
        if attrs.get("hidden") == "":
            del attrs["hidden"]
        if isinstance(node, DelimiterRun):
            state.emit(PendingAttributes(scanner.text[start:end], attrs, start), end)
        else:
            # One list per construct; a second list is ordinary Markdown.
            if node.attributes:
                return False
            previous.node = replace(node, attributes=attrs)
            scanner.advance_to(end)
            if state.syntax is not None:
                state.syntax.record('attribute', start, end, 'marker')
        return True


class RubyRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        if (not state.allow_ruby or scanner.current != '{'
                or (bounds := scanner.ruby_bounds()) is None):
            return False
        pipe, end = bounds
        start = scanner.position
        syntax = state.syntax
        if syntax is not None:
            for a, b in ((start, start + 1), (pipe, pipe + 1), (end, end + 1)):
                syntax.record('ruby', a, b, 'marker')
            syntax.record('ruby.base', start + 1, pipe)
            syntax.record('ruby.reading', pipe + 1, end)
        assert state.nested_parse is not None
        children = state.nested_parse(scanner.text[start + 1:pipe], context, scanner.line,
                              FragmentView(syntax, start + 1) if syntax is not None else None)
        state.emit(Ruby(contents=children, reading=scanner.text[pipe + 1:end]), end + 1)
        return True
