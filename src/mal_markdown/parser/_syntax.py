"""Optional parser-side captures. All output offsets slice the original Python str."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
import re
from typing import Literal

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
        offset = self.original + position - self.start
        return offset + bisect_left(self.compressed, position) if self.compressed else offset


Role = Literal['marker', 'content']
Bounds = tuple[int, int]
Window = tuple[int, int]
LocalCapture = tuple[str, int, int, Role]


@dataclass(slots=True)
class Fragment:
    """A complete inline input with the physical segments needed for output."""
    segments: tuple[Segment, ...]
    captures: list[Capture]
    raw: str = ''
    log: list[LocalCapture] | None = None
    window: Window | None = None
    # Only bound multiline inputs defer interiors. Transient definition maps
    # are consumed immediately and contain no nested inline spans.
    interiors: dict[tuple[str, Role], list[tuple[int, Bounds, int]]] | None = None

    def record(self, kind: str, start: int, end: int, role: Role = 'content') -> None:
        # Save logical offsets before window filtering or projection. An edit
        # may move this text, change its prefixes, or reveal different lines.
        if self.log is not None:
            self.log.append((kind, start, end, role))
        parts = self.segments
        if not parts or end <= parts[0].start or start >= parts[-1].end or start >= end:
            return
        bounds = (start, -end)
        if len(parts) == 1:
            self._project(parts[0], kind, role, bounds)
            return
        first = bisect_right(parts, start, key=lambda part: part.end)
        last = bisect_left(parts, end, key=lambda part: part.start) - 1
        if first > last:
            return
        self._project(parts[first], kind, role, bounds)
        if last != first:
            self._project(parts[last], kind, role, bounds)
        if last > first + 1:
            if self.interiors is None:
                for i in range(first + 1, last):
                    self._project(parts[i], kind, role, bounds)
            else:
                self.interiors.setdefault((kind, role), []).append((first + 1, bounds, last))

    def _project(self, part: Segment, kind: str, role: Role, bounds: Bounds) -> None:
        left = max(bounds[0], part.start)
        right = min(-bounds[1], part.end)
        if left < right:
            start, end = part.offset(left), part.offset(right)
            if self.window is None or (start < self.window[1] and end > self.window[0]):
                self.captures.append(Capture(start, end, kind, role, bounds))

    def finish(self) -> None:
        """Project full interior lines once per kind, retaining innermost bounds.

        The two edge lines were handled separately because either can contain
        multiple boundaries. On interior lines each occurrence covers the
        entire segment. Sweep their start/stop indices instead of expanding
        a depth-by-line-count product for nested emphasis or images.
        """
        if not self.interiors:
            return
        for (kind, role), intervals in self.interiors.items():
            intervals.sort()
            active: list[tuple[Bounds, int]] = []
            i = line = 0
            while i < len(intervals) or active:
                if not active:
                    line = intervals[i][0]
                while i < len(intervals) and intervals[i][0] == line:
                    _, bounds, stop = intervals[i]
                    active.append((bounds, stop))
                    i += 1
                while active and active[-1][1] <= line:
                    active.pop()
                if active:
                    self._project(self.segments[line], kind, role, active[-1][0])
                line += 1
        self.interiors.clear()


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

    def __init__(self, source: str, window: Window | None = None) -> None:
        if not isinstance(source, str):
            raise TypeError('Markdown source must be a string')
        self.window = window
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

    def _visible(self, start: int, end: int) -> bool:
        if self.window is None:
            return True
        left, right = self.window
        return start < right and end > left and left < right

    def marker(self, kind: str, start: int, end: int) -> None:
        """Record a single-line marker in original coordinates."""
        if start < end and self._visible(start, end):
            self.captures.append(Capture(start, end, kind, 'marker'))

    def content(self, kind: str, start: int, end: int) -> None:
        """Record a single-line body in original coordinates."""
        if start < end and self._visible(start, end):
            self.captures.append(Capture(start, end, kind, 'content'))

    def tagged(self, prefix: str, tags: tuple[str, ...], start: int, end: int) -> None:
        """Preserve tag order when an embedded language supplies coincident spans."""
        if self._visible(start, end):
            for index, tag in enumerate(tags):
                self.captures.append(Capture(start, end, prefix + tag, 'content', (index, 0)))

    def literal(self, kind: str, line: LineScanner, indent: int = 0) -> None:
        """Exclude container prefixes, stripped indentation and synthetic padding."""
        base = self.original(line.line.start)
        self.content(kind, base + line.after_columns(indent).text_offset,
                     base + len(line.raw_text))

    def bind(self, key: FragmentKey, segments: tuple[Segment, ...], raw: str) -> Fragment:
        if self.window is not None:
            segments = tuple(s for s in segments if self._visible(s.original, s.offset(s.end)))
        fragment = Fragment(segments, self.captures, raw, window=self.window)
        if segments or self.window is None:
            self.fragments[key] = fragment
            if len(segments) > 2:
                fragment.interiors = {}
        return fragment

    def paragraph(self, key: int, lines: list[str], starts: list[int], raw: str,
                  trim: int = 0) -> Fragment:
        return self.bind(key, self._segments(lines, starts, trim), raw)

    def line_map(self, lines: list[str], starts: list[int]) -> Fragment:
        return Fragment(self._segments(lines, starts, 0), self.captures, window=self.window)

    def _segments(self, lines: list[str], starts: list[int], trim: int) -> tuple[Segment, ...]:
        # Newlines are holes. A task marker can consume several initial lines.
        parts = []
        pos = -trim
        for text, start in zip(lines, starts, strict=True):
            end = pos + len(text)
            if end > 0:
                parts.append(Segment(max(pos, 0), end, self.content_starts[start] - min(pos, 0)))
            pos = end + 1
        return tuple(parts)

    def finish(self) -> tuple[Capture, ...]:
        # Block reclassification and definition resolution happen out of source order.
        # Keep full bounds for sorting. Clip only the final disjoint ranges.
        self.captures.sort(key=lambda c: (c.start, -c.end, c.role, c.local,
                                          _priority(c.kind), c.kind))
        return tuple(self.captures)


class FragmentView(Fragment):
    """Project child inline offsets into the containing fragment and cache log."""

    def __init__(self, parent: Fragment, offset: int) -> None:
        super().__init__((), parent.captures)
        self.parent = parent
        self.offset = offset

    def record(self, kind: str, start: int, end: int, role: Role = 'content') -> None:
        self.parent.record(kind, start + self.offset, end + self.offset, role)
