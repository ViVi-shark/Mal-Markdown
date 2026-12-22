"""Cursor over normalized inline source; index complete backtick runs once."""
from bisect import bisect_left
from dataclasses import dataclass, field
import re

from ..common.link_syntax import DestinationIndex


@dataclass(slots=True)
class InlineScanner:
    text: str
    position: int = 0
    line: int | None = field(default=None, kw_only=True)
    _ruby_pipes: list[int] | None = field(default=None, init=False, repr=False)
    _ticks: dict[int, list[int]] = field(init=False, default_factory=dict, repr=False)

    email_floor: int = field(init=False, default=0, repr=False)
    last_closing_bracket: int = field(init=False)
    _destination_index: DestinationIndex = field(init=False, repr=False)
    _terminators: dict[str, tuple[int, int]] = field(init=False, default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self.last_closing_bracket = self.text.rfind(']')
        self._destination_index = DestinationIndex(self.text)
        for match in re.finditer(r'`+', self.text):
            self._ticks.setdefault(len(match[0]), []).append(match.start())

    @property
    def done(self) -> bool:
        return self.position >= len(self.text)

    @property
    def current(self) -> str:
        return self.text[self.position:self.position + 1]

    def advance_to(self, end: int) -> None:
        if not self.position < end <= len(self.text):
            raise ValueError('inline cursor must advance within source')
        if self.line is not None:
            self.line += self.text.count('\n', self.position, end)
        self.position = end

    def closing_ticks(self, length: int, after: int) -> int | None:
        starts = self._ticks.get(length, [])
        index = bisect_left(starts, after)
        return starts[index] if index < len(starts) else None

    def bare_destination_end(self, start: int) -> int | None:
        return self._destination_index.bare_end(start)

    def find_terminator(self, marker: str, start: int) -> int:
        """Reuse the next match (or its absence) for monotonically later searches."""
        previous = self._terminators.get(marker)
        if previous is not None:
            begin, end = previous
            if start >= begin and (end == -1 or end >= start):
                return end
        end = self.text.find(marker, start)
        self._terminators[marker] = (start, end)
        return end

    def ruby_bounds(self) -> tuple[int, int] | None:
        """Find the earliest valid pipe and close brace on this physical line."""
        start = self.position
        if self._ruby_pipes is None:
            self._ruby_pipes = [m.start() for m in re.finditer(r'(?<=[^\\|])\|', self.text)]
        index = bisect_left(self._ruby_pipes, start + 2)
        if index >= len(self._ruby_pipes):
            return None
        pipe = self._ruby_pipes[index]
        end = self.find_terminator('}', pipe + 2)
        newline = self.find_terminator('\n', start + 1)
        if end == -1 or (newline != -1 and end > newline):
            return None
        return pipe, end
