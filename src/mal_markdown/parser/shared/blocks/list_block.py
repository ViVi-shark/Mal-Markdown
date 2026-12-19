"""List markers, indentation and paragraph interruption rules."""
import re
from dataclasses import dataclass
from ...source import LineScanner, SourceLine

_MARKER = re.compile(r'([-+*]|[0-9]{1,9}[.)])(?=[ \t]|$)')


@dataclass(frozen=True, slots=True)
class ListMarker:
    delimiter: str
    start: int | None
    width: int
    remainder: SourceLine
    empty: bool
    length: int

    @property
    def ordered(self) -> bool:
        return self.start is not None

    def interrupts(self) -> bool:
        return not self.empty and (not self.ordered or self.start == 1)


def list_marker(line: LineScanner) -> ListMarker | None:
    if line.indent >= 4:
        return None
    match = _MARKER.match(line.raw_text, line.content_offset)
    if match is None:
        return None
    marker = match[0]
    rest = LineScanner(line.after_prefix(len(marker)))
    padding = rest.indent if not rest.blank and 1 <= rest.indent <= 4 else 1
    return ListMarker(marker[-1], int(marker[:-1]) if len(marker) > 1 else None,
                      line.indent + len(marker) + padding,
                      rest.after_columns(padding), rest.blank, len(marker))
