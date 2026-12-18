"""Extract leading reference definitions from a paragraph, not its interior."""
from ..common.escapes import decode_escapes_and_entities
from ..common.link_syntax import scan_label, scan_destination, scan_title
from ..common.references import ReferenceDefinition
from ....nodes import LinkDefinition, SourceSpan
from ...context import ParseContext
from .state import Frame


def _space(text: str, i: int, *, newline: bool = False) -> int:
    while i < len(text) and text[i] in ' \t':
        i += 1
    if newline and i < len(text) and text[i] == '\n':
        return _space(text, i + 1)
    return i


def _line_end(text: str, i: int) -> int | None:
    i = _space(text, i)
    if i == len(text):
        return i
    return i + 1 if text[i] == '\n' else None


def scan_definition(text: str, start: int = 0) -> tuple[str, ReferenceDefinition, int] | None:
    label = scan_label(text, start)
    if label is None or text[label[1]:label[1]+1] != ':':
        return None
    destination = scan_destination(text, _space(text, label[1] + 1, newline=True))
    if destination is None:
        return None
    raw, end = destination
    plain_end = _line_end(text, end)
    title_start = _space(text, end, newline=True)
    title = scan_title(text, title_start) if title_start > end else None
    if title is not None:
        title_end = _line_end(text, title[1])
        if title_end is not None:
            return label[0], ReferenceDefinition(decode_escapes_and_entities(raw),
                                                  decode_escapes_and_entities(title[0])), title_end
    if plain_end is not None:
        return label[0], ReferenceDefinition(decode_escapes_and_entities(raw)), plain_end
    return None


def extract_definitions(frame: Frame, context: ParseContext) -> int:
    """Register leading definitions in order; return number of consumed lines."""
    lines = frame.lines
    if not lines or not lines[0].startswith('['):
        return 0
    text = '\n'.join(lines)
    pos = 0
    consumed = 0
    while pos < len(text):
        found = scan_definition(text, pos)
        if found is None:
            break
        label, definition, end = found
        context.references.register(label, definition)
        start = frame.line_starts[consumed]
        consumed += text.count('\n', pos, end) + int(text[end - 1] != '\n')
        stop = frame.line_starts[consumed] if consumed < len(lines) else frame.end
        context.link_definitions.append(LinkDefinition(
            label, definition.destination, definition.title,
            source=SourceSpan(start, stop), line=context.line_at(start),
        ))
        pos = end
    return consumed
