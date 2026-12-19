"""Map parser captures to editor-neutral spans in original source coordinates."""
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .nodes import Document
from .nodes.base import require_string
from .parser import MarkdownParser, MarkdownSpec
from .parser._syntax import Capture


@dataclass(frozen=True, slots=True)
class HighlightSpan:
    """One half-open interval with tags ordered from outermost to innermost."""
    start: int
    end: int
    tags: tuple[str, ...]

    def __post_init__(self) -> None:
        if type(self.start) is not int or type(self.end) is not int:
            raise TypeError('highlight offsets must be integers')
        if not 0 <= self.start < self.end:
            raise ValueError('highlight offsets must satisfy 0 <= start < end')
        if not isinstance(self.tags, tuple) or not all(isinstance(t, str) for t in self.tags):
            raise TypeError('tags must be a tuple of strings')
        if not self.tags or '' in self.tags or len(set(self.tags)) != len(self.tags):
            raise ValueError('tags must contain distinct, nonempty names')


@dataclass(frozen=True, slots=True)
class Analysis:
    """The semantic document and highlights produced by one parse."""
    document: Document
    highlights: tuple[HighlightSpan, ...]


def _tag(capture: Capture) -> str:
    kind = capture.kind
    if capture.role == 'marker':
        if kind in ('table.pipe', 'table.delimiter'):
            return 'punctuation.table'
        if kind == 'alert':
            return 'alert.marker'
        return 'punctuation.' + kind
    if kind.startswith('heading.') or kind in ('emphasis', 'strong', 'strikethrough'):
        return 'markup.' + kind
    return kind


def _flatten(captures: tuple[Capture, ...]) -> tuple[HighlightSpan, ...]:
    # The recorder orders openings outside-in. Preserve that order even when
    # several nested ranges project to the exact same part of a physical line.
    events: list[tuple[int, bool, int, str]] = []
    for index, capture in enumerate(captures):
        tag = _tag(capture)
        events.append((capture.start, True, index, tag))
        events.append((capture.end, False, index, tag))
    # Each tag keeps its active occurrences in opening order. Only the innermost
    # occurrence is visible. Work per boundary depends on distinct tags, not depth.
    active: dict[str, dict[int, None]] = {}
    spans: list[HighlightSpan] = []
    previous = 0
    for pos, opening, index, tag in sorted(events):
        if previous < pos and active:
            tags = tuple(sorted(active, key=lambda name: next(reversed(active[name]))))
            start = previous
            if spans and spans[-1].end == start and spans[-1].tags == tags:
                start = spans.pop().start
            spans.append(HighlightSpan(start, pos, tags))
        if opening:
            active.setdefault(tag, {})[index] = None
        else:
            del active[tag][index]
            if not active[tag]:
                del active[tag]
        previous = pos
    return tuple(spans)


def analyze(source: str, *, spec: str = MarkdownSpec.COMMONMARK,
            line_numbers: bool = False) -> Analysis:
    """Parse once. Line numbers affect the document only, never the spans."""
    parser = MarkdownParser(spec=spec, line_numbers=line_numbers)
    document, captures = parser._parse_with_syntax(source)
    return Analysis(document, _flatten(captures))


def highlight(source: str, *, spec: str = MarkdownSpec.COMMONMARK) -> tuple[HighlightSpan, ...]:
    """Return sorted, disjoint spans indexed by Unicode code point in source."""
    return analyze(source, spec=spec).highlights


def convert_offsets(
    source: str, spans: Iterable[HighlightSpan], *, unit: Literal['utf-8', 'utf-16'],
) -> tuple[HighlightSpan, ...]:
    """Convert code point spans to UTF-8 bytes or UTF-16 code units without a BOM."""
    require_string(source, 'Markdown source')
    if unit not in ('utf-8', 'utf-16'):
        raise ValueError("unit must be 'utf-8' or 'utf-16'")
    encoding, divisor = ('utf-8', 1) if unit == 'utf-8' else ('utf-16-le', 2)
    result = []
    cursor = offset = 0
    for span in spans:
        if span.start < cursor or span.end > len(source):
            raise ValueError('spans must be sorted, disjoint and within the source')
        start = offset + len(source[cursor:span.start].encode(encoding)) // divisor
        offset = start + len(source[span.start:span.end].encode(encoding)) // divisor
        result.append(HighlightSpan(start, offset, span.tags))
        cursor = span.end
    return tuple(result)
