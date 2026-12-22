"""Opening/closing brackets, link/image reduction and emphasis boundaries."""
from ...context import ParseContext
from ...spec import MarkdownSpec
from ..common.escapes import decode_escapes_and_entities
from ....nodes import Image, Text
from .bracket import Bracket
from .image import resource_node
from .link import resolve_target
from .state import InlineState


class BracketRule:
    def try_parse(self, state: InlineState, context: ParseContext) -> bool:
        scanner = state.scanner
        text, start = scanner.text, scanner.position
        image = text.startswith('![', start)
        if image or scanner.current == '[':
            end = start + (2 if image else 1)
            # Without any later raw closing bracket, this opener cannot
            # reduce. Keep it in the text buffer rather than creating anchors.
            if scanner.last_closing_bracket < end:
                state.add_text(text[start:end], end)
                return True
            token = state.emit(Text(text[start:end]), end)
            state.brackets.push(Bracket(token, start, end, image))
            return True
        if scanner.current != ']':
            return False
        opening = state.brackets.peek()
        if opening is None:
            return False
        state.brackets.pop()
        target = (resolve_target(scanner, start, opening, context.references, state.syntax)
                  if state.brackets.active(opening) else None)
        if target is None:
            # The closing bracket was recognized but no resource formed.
            state.add_text(']', start + 1)
            return True
        if (syntax := state.syntax) is not None:
            syntax.record('link', opening.position, opening.label_start, 'marker')
            syntax.record('image.alt' if opening.image else 'link.text', opening.label_start,
                          start)
            syntax.record('link', start, start + 1, 'marker')
            if target.end > start + 1:
                syntax.record('link', start + 1, start + 2, 'marker')
                if text[start + 1] == '[':
                    syntax.record('link.label', start + 2, target.end - 1)
                syntax.record('link', target.end - 1, target.end, 'marker')
        state.flush_text()
        state.delimiters.process(state.sequence, bottom=opening.position, syntax=state.syntax)
        children = state.sequence.take_between(opening.token, state.sequence.tail)
        assert isinstance(opening.token.node, Text)
        line = opening.token.node.line
        if opening.image and context.spec == MarkdownSpec.VFM:
            # Visible image labels are disjoint. Bound additional duplicate
            # literal text for deeply nested images (which are not rendered
            # as images inside the alt attribute).
            size = start - opening.label_start
            alt = None
            if not state.brackets.image_depth or state.nested_alt_size + size <= len(text) * 4:
                alt = decode_escapes_and_entities(text[opening.label_start:start])
                if state.brackets.image_depth:
                    state.nested_alt_size += size
            opening.token.node = Image(
                contents=children, destination=target.definition.destination,
                title=target.definition.title, line=line, alt_text=alt, reference=target.reference,
            )
        else:
            opening.token.node = resource_node(opening.image, target, children, line)
        scanner.advance_to(target.end)
        if not opening.image:
            state.brackets.deactivate_links(start)
        return True
