"""Map parser captures to editor-neutral spans in original source coordinates."""
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
from typing import Literal

from .nodes import Document
from .nodes.base import require_string
from .parser import MarkdownParser, MarkdownSpec
from .parser._syntax import Capture, Window
from .parser.core import InlineCache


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


@lru_cache(maxsize=128)
def _tag(kind: str, role: str) -> str:
    if role == 'marker':
        if kind in ('table.pipe', 'table.delimiter'):
            return 'punctuation.table'
        if kind == 'alert':
            return 'alert.marker'
        return 'punctuation.' + kind
    if kind.startswith('heading.') or kind in ('emphasis', 'strong', 'strikethrough'):
        return 'markup.' + kind
    return kind


def _ranges(
    captures: tuple[Capture, ...],
) -> Iterator[tuple[int, int, tuple[str, ...]]]:
    """Merge sorted openings with pending endings without a second event array."""
    active: dict[str, list[int]] = {}
    endings: list[tuple[int, str]] = []
    i = previous = 0
    while i < len(captures) or endings:
        if not endings:
            # Most markers and literal lines have no overlapping context.
            capture = captures[i]
            if i + 1 == len(captures) or captures[i + 1].start >= capture.end:
                yield capture.start, capture.end, (_tag(capture.kind, capture.role),)
                i += 1
                continue
        if i == len(captures) or (endings and endings[0][0] <= captures[i].start):
            pos = endings[0][0]
        else:
            pos = captures[i].start
        if previous < pos and active:
            yield previous, pos, tuple(sorted(active, key=lambda name: active[name][-1]))
        # Finish before opening at the same point. The last live occurrence
        # determines each tag's position, including repeated nested tags.
        while endings and endings[0][0] == pos:
            _, tag = heappop(endings)
            stack = active.get(tag)
            if stack:
                while stack and captures[stack[-1]].end <= pos:
                    stack.pop()
                if not stack:
                    del active[tag]
        while i < len(captures) and captures[i].start == pos:
            capture = captures[i]
            tag = _tag(capture.kind, capture.role)
            active.setdefault(tag, []).append(i)
            heappush(endings, (capture.end, tag))
            i += 1
        previous = pos


def _flatten(captures: tuple[Capture, ...], window: Window | None) -> tuple[HighlightSpan, ...]:
    spans: list[HighlightSpan] = []
    for left, right, tags in _ranges(captures):
        if window is not None:
            left, right = max(left, window[0]), min(right, window[1])
            if left >= right:
                continue
        if spans and spans[-1].end == left and spans[-1].tags == tags:
            left = spans.pop().start
        spans.append(HighlightSpan(left, right, tags))
    return tuple(spans)


def _window(source: str, start: int, end: int | None) -> Window | None:
    if not isinstance(source, str):
        raise TypeError('Markdown source must be a string')
    if end is None:
        end = len(source)
    if type(start) is not int or type(end) is not int:
        raise TypeError('start and end must be integers')
    if not 0 <= start <= end <= len(source):
        raise ValueError('highlight range must satisfy 0 <= start <= end <= len(source)')
    return None if start == 0 and end == len(source) else (start, end)


def analyze(source: str, *, spec: str = MarkdownSpec.COMMONMARK, line_numbers: bool = False,
            start: int = 0, end: int | None = None, vfm_math: bool = True) -> Analysis:
    """Return the entire document and highlights clipped to [start, end)."""
    parser = MarkdownParser(spec=spec, line_numbers=line_numbers, vfm_math=vfm_math)
    window = _window(source, start, end)
    document, captures = parser._parse_with_syntax(source, window)
    return Analysis(document, _flatten(captures, window))


def highlight(source: str, *, spec: str = MarkdownSpec.COMMONMARK,
              start: int = 0, end: int | None = None,
              vfm_math: bool = True) -> tuple[HighlightSpan, ...]:
    """Return disjoint spans in original code points, clipped to [start, end)."""
    parser = MarkdownParser(spec=spec, vfm_math=vfm_math)
    window = _window(source, start, end)
    if start == end:
        require_string(source, 'Markdown source')
        return ()
    return _flatten(parser._syntax_only(source, window), window)


class HighlightSession:
    """Reuse unchanged inline parses between edits to one document.

    Supply the complete current source each time. Each call reads all block
    structure and definitions, and reprojects syntax using the new offsets.
    Use one session per editor buffer and call it sequentially.
    """

    def __init__(self, *, spec: str = MarkdownSpec.COMMONMARK, vfm_math: bool = True) -> None:
        self._parser = MarkdownParser(spec=spec, vfm_math=vfm_math)
        self._cache = InlineCache()

    def clear(self) -> None:
        """Drop the previous revision's text, definitions and syntax records."""
        self._cache = InlineCache()

    def highlight(self, source: str, *, start: int = 0,
                  end: int | None = None) -> tuple[HighlightSpan, ...]:
        """Get the same spans as highlight() with this session's specification."""
        window = _window(source, start, end)
        if start == end:
            require_string(source, 'Markdown source')
            self.clear()
            return ()
        captures = self._parser._syntax_only(source, window, self._cache)
        return _flatten(captures, window)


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
