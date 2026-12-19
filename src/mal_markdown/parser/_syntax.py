"""Optional parser-side captures. All output offsets slice the original Python str."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
import re
from typing import Literal

from ..nodes.base import require_string
from .source import LineScanner


@dataclass(frozen=True, slots=True)
class Capture:
    """A confirmed construct or marker. Nested captures may overlap."""
    start: int
    end: int
    kind: str
    role: Literal['marker', 'content']
    # Unclipped local bounds distinguish nesting on continuation lines.
    local: tuple[int, int] = field(default=(0, 0), compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class Segment:
    """One physical line of a fragment, excluding its container prefixes.

    start/end are local to the fragment. original is the original source
    position of start. Each compressed character (a table's escaped pipe)
    occupies two source characters instead of one.
    """
    start: int
    end: int
    original: int
    compressed: tuple[int, ...] = ()

    def offset(self, position: int) -> int:
        return self.original + position - self.start + bisect_left(self.compressed, position)


@dataclass(slots=True)
class Fragment:
    """Project a local range through just the segments it intersects."""
    segments: tuple[Segment, ...]
    captures: list[Capture]

    def record(self, kind: str, start: int, end: int,
               role: Literal['marker', 'content'] = 'content') -> None:
        bounds = (start, -end)
        index = bisect_right(self.segments, start, key=lambda part: part.end)
        while index < len(self.segments):
            part = self.segments[index]
            if part.start >= end:
                break
            left, right = max(start, part.start), min(end, part.end)
            if left < right:
                self.captures.append(Capture(part.offset(left), part.offset(right),
                                             kind, role, bounds))
            index += 1


# A leaf starts on a unique physical line. Tables also need row and column.
FragmentKey = int | tuple[int, int, int]


def _priority(kind: str) -> int:
    # Context encloses inline content, which in turn encloses decoded text.
    if kind.startswith('heading.') or kind == 'table.header':
        return 0
    if kind in ('escape', 'entity', 'emoji', 'html', 'link.destination'):
        return 2
    return 1


class SyntaxRecorder:
    """Document-local side tables, discarded when the two parsing phases finish."""

    def __init__(self, source: str) -> None:
        require_string(source, 'Markdown source')
        self._bom = int(source.startswith('\ufeff'))
        # Normalized boundaries immediately after each collapsed CRLF.
        # Lone CR and NUL replacement preserve the number of code points.
        self._breaks = [m.end() - self._bom - n
                        for n, m in enumerate(re.finditer(r'\r\n', source), 1)]
        self.captures: list[Capture] = []
        # Normalized physical-line start -> original offset after all prefixes.
        self.content_starts: dict[int, int] = {}
        self.fragments: dict[FragmentKey, Fragment] = {}

    def original(self, offset: int) -> int:
        return offset + self._bom + bisect_right(self._breaks, offset)

    def content_start(self, line: LineScanner) -> int:
        return self.original(line.line.start + line.content_offset)

    def marker(self, kind: str, start: int, end: int) -> None:
        """Record a single-line marker in original coordinates."""
        if start < end:
            self.captures.append(Capture(start, end, kind, 'marker'))

    def content(self, kind: str, start: int, end: int) -> None:
        """Record a single-line body in original coordinates."""
        if start < end:
            self.captures.append(Capture(start, end, kind, 'content'))

    def literal(self, kind: str, line: LineScanner, indent: int = 0) -> None:
        """Exclude container prefixes, stripped indentation and synthetic padding."""
        base = self.original(line.line.start)
        self.content(kind, base + line.after_columns(indent).text_offset,
                     base + len(line.raw_text))

    def bind(self, key: FragmentKey, segments: tuple[Segment, ...]) -> Fragment:
        fragment = Fragment(segments, self.captures)
        self.fragments[key] = fragment
        return fragment

    def paragraph(self, key: int, lines: list[str], starts: list[int], trim: int = 0) -> Fragment:
        fragment = self.line_map(lines, starts, trim)
        self.fragments[key] = fragment
        return fragment

    def line_map(self, lines: list[str], starts: list[int], trim: int = 0) -> Fragment:
        # Newlines are holes. A task marker can consume several initial lines.
        parts = []
        pos = -trim
        for text, start in zip(lines, starts, strict=True):
            end = pos + len(text)
            if end > 0:
                parts.append(Segment(max(pos, 0), end, self.content_starts[start] - min(pos, 0)))
            pos = end + 1
        return Fragment(tuple(parts), self.captures)

    def finish(self) -> tuple[Capture, ...]:
        # Block reclassification and definition resolution happen out of source order.
        self.captures.sort(key=lambda c: (c.start, -c.end, c.role, c.local,
                                          _priority(c.kind), c.kind))
        return tuple(self.captures)
