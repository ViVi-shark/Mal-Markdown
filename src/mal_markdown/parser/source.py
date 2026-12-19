"""Normalized source lines and CommonMark four-column tab indentation."""

import re
from dataclasses import dataclass, field
from typing import Iterator

from ..nodes.base import require_string


@dataclass(slots=True)
class _LineBuffer:
    text: str
    # (first possible marker, third-from-last marker), or an empty range.
    _thematic: tuple[int, int] | None = None

    def thematic_suffix(self, offset: int) -> bool:
        if self._thematic is None:
            text = self.text
            i = len(text) - 1
            while i >= 0 and text[i] in ' \t':
                i -= 1
            marker = text[i] if i >= 0 else ''
            first, third, count = 0, -1, 0
            if marker in ('*', '-', '_'):
                while i >= 0 and text[i] in (marker, ' ', '\t'):
                    if text[i] == marker:
                        count += 1
                        if count == 3:
                            third = i
                    i -= 1
                first = i + 1
            self._thematic = first, third
        first, third = self._thematic
        return first <= offset <= third


@dataclass(frozen=True, slots=True, init=False, eq=False, repr=False)
class SourceLine:
    """Physical offsets plus a lazy view of the unconsumed line.

    Only a partially consumed tab needs synthetic padding. The public text
    property materializes the logical line when a leaf actually needs it.
    """
    _buffer: _LineBuffer
    _offset: int
    _padding: int
    start: int
    end: int
    number: int
    has_ending: bool
    column: int = 0

    def __init__(self, text: str, start: int, end: int, number: int,
                 has_ending: bool, column: int = 0) -> None:
        object.__setattr__(self, '_buffer', _LineBuffer(text))
        object.__setattr__(self, '_offset', 0)
        object.__setattr__(self, '_padding', 0)
        object.__setattr__(self, 'start', start)
        object.__setattr__(self, 'end', end)
        object.__setattr__(self, 'number', number)
        object.__setattr__(self, 'has_ending', has_ending)
        object.__setattr__(self, 'column', column)

    @property
    def text_offset(self) -> int:
        """Offset of the first real character of this view in the physical line."""
        return self._offset

    @property
    def text(self) -> str:
        return ' ' * self._padding + self._buffer.text[self._offset:]

    def _values(self) -> tuple[str, int, int, int, bool, int]:
        return self.text, self.start, self.end, self.number, self.has_ending, self.column

    def __eq__(self, other: object) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        assert isinstance(other, SourceLine)
        return self._values() == other._values()

    def __hash__(self) -> int:
        return hash(self._values())

    def __repr__(self) -> str:
        return (f'SourceLine(text={self.text!r}, start={self.start}, end={self.end}, '
                f'number={self.number}, has_ending={self.has_ending}, column={self.column})')

    def _view(self, offset: int, padding: int, columns: int) -> 'SourceLine':
        line = object.__new__(SourceLine)
        object.__setattr__(line, '_buffer', self._buffer)
        object.__setattr__(line, '_offset', offset)
        object.__setattr__(line, '_padding', padding)
        object.__setattr__(line, 'start', self.start)
        object.__setattr__(line, 'end', self.end)
        object.__setattr__(line, 'number', self.number)
        object.__setattr__(line, 'has_ending', self.has_ending)
        object.__setattr__(line, 'column', self.column + columns)
        return line


class SourceReader:
    """Validate scalar values; normalize initial BOM, CR/LF and NUL."""

    def __init__(self, source: str) -> None:
        require_string(source, "Markdown source")
        self.text = (source.removeprefix("\ufeff")
                     .replace("\r\n", "\n").replace("\r", "\n")
                     .replace("\x00", "\ufffd"))

    def __iter__(self) -> Iterator[SourceLine]:
        start = 0
        number = 1
        while start < len(self.text):
            stop = self.text.find("\n", start)
            has_ending = stop != -1
            end = stop + 1 if has_ending else len(self.text)
            yield SourceLine(
                self.text[start:stop if has_ending else end],
                start, end, number, has_ending,
            )
            start = end
            number += 1


_INDENT = re.compile(r'[ \t]*')


@dataclass(frozen=True, slots=True)
class LineScanner:
    """Inspect indentation without copying residual text or expanding interior tabs."""

    line: SourceLine
    first_nonspace: int = field(init=False)
    indent: int = field(init=False)
    content_offset: int = field(init=False)

    def __post_init__(self) -> None:
        line = self.line
        text = line._buffer.text
        start = line._offset
        column = line._padding
        if start == len(text) or text[start] not in ' \t':
            end = start
        else:
            match = _INDENT.match(text, start)
            assert match is not None
            end = match.end()
            if text.find('\t', start, end) == -1:
                column += end - start
            else:
                for i in range(start, end):
                    column += 1 if text[i] == ' ' else 4 - (line.column + column) % 4
        object.__setattr__(self, 'first_nonspace', line._padding + end - start)
        object.__setattr__(self, 'indent', column)
        object.__setattr__(self, 'content_offset', end)

    @property
    def raw_text(self) -> str:
        return self.line._buffer.text

    @property
    def blank(self) -> bool:
        return self.content_offset == len(self.raw_text)

    @property
    def first(self) -> str:
        return self.raw_text[self.content_offset:self.content_offset + 1]

    @property
    def content(self) -> str:
        return self.raw_text[self.content_offset:]

    def thematic_suffix(self) -> bool:
        return self.line._buffer.thematic_suffix(self.content_offset)

    def strip_indent(self, columns: int) -> str:
        """Remove up to `columns` indentation columns, not literal characters."""
        return self.after_columns(columns).text

    def after_columns(self, columns: int) -> SourceLine:
        if columns < 0:
            raise ValueError('columns must be nonnegative')
        line = self.line
        target = min(columns, self.indent)
        if target == 0:
            return line
        if target <= line._padding:
            return line._view(line._offset, line._padding - target, target)
        i, column = line._offset, line._padding
        # For all indentation, reuse the already computed end.
        if target == self.indent:
            return line._view(self.content_offset, 0, target)
        while column < target:
            column += 1 if self.raw_text[i] == ' ' else 4 - (line.column + column) % 4
            i += 1
        return line._view(i, column - target, target)

    def after_prefix(self, length: int) -> SourceLine:
        """Consume leading indentation and `length` non-tab marker characters."""
        return self.line._view(self.content_offset + length, 0, self.indent + length)
