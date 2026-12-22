"""Extract leading reference definitions from a paragraph, not its interior."""
from ..._syntax import Fragment
from ..common.escapes import decode_escapes_and_entities
from ..common.link_syntax import record_target, scan_label, scan_destination, scan_title
from ..common.references import ReferenceDefinition
from ....nodes import LinkDefinition, SourceSpan
from ...context import ParseContext
from ...spec import MarkdownSpec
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


def scan_definition(text: str, start: int = 0, *, syntax: Fragment | None = None,
                    ) -> tuple[str, ReferenceDefinition, int] | None:
    label = scan_label(text, start)
    if label is None or text[label[1]:label[1]+1] != ':':
        return None
    begin = _space(text, label[1] + 1, newline=True)
    destination = scan_destination(text, begin)
    if destination is None:
        return None
    raw, end = destination
    plain_end = _line_end(text, end)
    title_start = _space(text, end, newline=True)
    title = scan_title(text, title_start) if title_start > end else None
    title_end = _line_end(text, title[1]) if title is not None else None
    finish = title_end if title_end is not None else plain_end
    if finish is None:
        return None
    title_text = None
    bounds = None
    if title is not None and title_end is not None:
        title_text = decode_escapes_and_entities(title[0])
        bounds = title_start, title[1]
    if syntax is not None:
        syntax.record('link', start, start + 1, 'marker')
        syntax.record('link.label', start + 1, label[1] - 1)
        syntax.record('link', label[1] - 1, label[1] + 1, 'marker')
        record_target(syntax, text, begin, end, bounds)
    return label[0], ReferenceDefinition(decode_escapes_and_entities(raw), title_text), finish


def extract_definitions(frame: Frame, context: ParseContext) -> int:
    """Register leading definitions in order; return number of consumed lines."""
    lines = frame.lines
    if not lines or not lines[0].startswith('['):
        return 0
    text = '\n'.join(lines)
    syntax = (context._syntax.line_map(lines, frame.line_starts)
              if context._syntax is not None else None)
    pos = 0
    consumed = 0
    while pos < len(text):
        begin = _space(text, pos) if context.spec == MarkdownSpec.VFM else pos
        if context.spec == MarkdownSpec.VFM and text.startswith('[^', begin):
            break
        found = scan_definition(text, begin, syntax=syntax)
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
