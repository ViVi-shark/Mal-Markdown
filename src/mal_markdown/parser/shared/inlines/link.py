"""Link target parsing and reference resolution, shared with images."""
import re
from dataclasses import dataclass

from ..._syntax import Fragment
from ..common.escapes import decode_escapes_and_entities
from ..common.link_syntax import record_target, scan_destination, scan_label, scan_title
from ..common.references import ReferenceDefinition, ReferenceMap
from .bracket import Bracket
from .scanner import InlineScanner
from .whitespace import space

_BLANK_LINE = re.compile(r'\n[ \t]*\n')


@dataclass(frozen=True, slots=True)
class LinkTarget:
    definition: ReferenceDefinition
    end: int
    reference: bool = False


def scan_inline_target(scanner: InlineScanner, start: int,
                       syntax: Fragment | None = None) -> LinkTarget | None:
    text = scanner.text
    if text[start:start+1] != '(':
        return None
    begin = space(text, start + 1)
    if text[begin:begin+1] == ')':
        return LinkTarget(ReferenceDefinition(''), begin + 1)
    # A title without a destination is possible only after leading whitespace.
    # Prefer a valid destination (e.g. [x]("title") is a URI).
    # Store source ranges, not sliced destination strings: failed candidates
    # may overlap a long suffix even when their parentheses are balanced.
    candidates: list[tuple[int, int, int]] = []
    if text[begin:begin+1] == '<':
        destination = scan_destination(text, begin)
        if destination is not None:
            _, end = destination
            candidates.append((begin + 1, end - 1, end))
    else:
        bare_end = scanner.bare_destination_end(begin)
        if bare_end is not None:
            candidates.append((begin, bare_end, bare_end))
    if begin > start + 1:
        candidates.append((start + 1, start + 1, start + 1))
    for raw_start, raw_end, end in candidates:
        pos = space(text, end)
        if text[pos:pos+1] == ')':
            if syntax is not None:
                record_target(syntax, text, min(begin, end), end)
            destination_text = decode_escapes_and_entities(text[raw_start:raw_end])
            return LinkTarget(ReferenceDefinition(destination_text), pos + 1)
        if pos == end:
            continue
        title = scan_title(text, pos)
        if title is None or _BLANK_LINE.search(title[0]):
            continue
        close = space(text, title[1])
        if text[close:close+1] == ')':
            if syntax is not None:
                record_target(syntax, text, min(begin, end), end, (pos, title[1]))
            definition = ReferenceDefinition(
                decode_escapes_and_entities(text[raw_start:raw_end]),
                decode_escapes_and_entities(title[0]),
            )
            return LinkTarget(definition, close + 1)
    return None


def resolve_target(
    scanner: InlineScanner, close: int, opening: Bracket, references: ReferenceMap,
    syntax: Fragment | None = None,
) -> LinkTarget | None:
    text = scanner.text
    end = close + 1
    inline = scan_inline_target(scanner, end, syntax)
    if inline is not None:
        return inline
    # A syntactically valid full label suppresses shortcut fallback, even when
    # undefined. An empty second pair selects the collapsed reference form.
    explicit = scan_label(text, end)
    if explicit is not None:
        label, finish = explicit
    else:
        implicit = scan_label(text, opening.label_start - 1)
        if implicit is None or implicit[1] != end:
            return None
        label = implicit[0]
        finish = end + 2 if text.startswith('[]', end) else end
    definition = references.resolve(label)
    return LinkTarget(definition, finish, reference=True) if definition is not None else None
