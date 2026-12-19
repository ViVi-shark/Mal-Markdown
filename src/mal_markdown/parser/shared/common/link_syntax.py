"""Shared CommonMark link lexemes; offsets are exclusive, input is not mutated."""
import string
import re
from array import array

from ..._syntax import Fragment


def record_target(fragment: Fragment, text: str, begin: int, end: int,
                  title: tuple[int, int] | None = None) -> None:
    """Record accepted destination and title lexemes before decoding."""
    if begin < end and text[begin] == '<':
        fragment.record('link', begin, begin + 1, 'marker')
        fragment.record('link', end - 1, end, 'marker')
        begin += 1
        end -= 1
    fragment.record('link.destination', begin, end)
    if title is not None:
        left, right = title
        fragment.record('link', left, left + 1, 'marker')
        fragment.record('link.title', left + 1, right - 1)
        fragment.record('link', right - 1, right, 'marker')


def escaped(text: str, i: int) -> bool:
    return text[i] == '\\' and i + 1 < len(text) and text[i + 1] in string.punctuation


def scan_label(text: str, i: int) -> tuple[str, int] | None:
    if i >= len(text) or text[i] != '[':
        return None
    start = i + 1
    i = start
    while i < len(text) and i - start <= 999:
        if escaped(text, i):
            i += 2
            continue
        if text[i] == '[':
            return None
        if text[i] == ']':
            label = text[start:i]
            return (label, i + 1) if label.strip(' \t\n\r') else None
        i += 1
    return None


def scan_destination(text: str, i: int) -> tuple[str, int] | None:
    if i >= len(text):
        return None
    if text[i] == '<':
        start = i + 1
        i = start
        while i < len(text):
            if escaped(text, i):
                i += 2
                continue
            if text[i] == '>':
                return text[start:i], i + 1
            if text[i] in '<\n':
                return None
            i += 1
        return None
    end, _ = _scan_bare_end(text, i)
    return (text[i:end], end) if end is not None else None


def _scan_bare_end(text: str, start: int) -> tuple[int | None, int]:
    """Endpoint and stopping position, without copying a candidate URI."""
    i = start
    depth = 0
    while i < len(text):
        c = text[i]
        if escaped(text, i):
            i += 2
            continue
        if ord(c) <= 32 or ord(c) == 127:
            break
        if c == '(':
            depth += 1
        elif c == ')':
            if depth == 0:
                break
            depth -= 1
        i += 1
    return (i if i > start and depth == 0 else None), i


def scan_title(text: str, i: int) -> tuple[str, int] | None:
    if i >= len(text) or text[i] not in '\"\'(':
        return None
    opener = text[i]
    closer = ')' if opener == '(' else opener
    start = i + 1
    i = start
    while i < len(text):
        if escaped(text, i):
            i += 2
            continue
        if text[i] == closer:
            return text[start:i], i + 1
        if opener == '(' and text[i] == '(':
            return None
        i += 1
    return None


_CONTROL = re.compile(r'[\x00-\x20\x7f]')


class DestinationIndex:
    """Lazy endpoint cache for overlapping bare destinations.

    A first scan is allocation-free. Only an overlapping subsequent query
    builds a reverse recurrence over the control-delimited suffix. This
    bounds repeated forward scans while avoiding per-character tables for
    ordinary successful links. Use 32-bit endpoints where representable.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self._start = 0
        self._stop = -1
        self._ends: array | None = None
        self._direct_end: int | None = None

    def bare_end(self, start: int) -> int | None:
        text = self.text
        if not 0 <= start < len(text):
            return None
        if not self._start <= start <= self._stop:
            end, stop = _scan_bare_end(text, start)
            self._start, self._stop, self._ends = start, stop, None
            self._direct_end = end
            return end
        if self._ends is None:
            if start == self._start:
                return self._direct_end
            # A second candidate inside the scanned range may overlap a long
            # failed search. Index the entire suffix, including any balanced
            # groups beyond the previous depth-zero stop.
            match = _CONTROL.search(text, start)
            stop = match.start() if match else len(text)
            size = stop - start
            bits = array('i').itemsize * 8
            code = 'i' if stop < (1 << (bits - 1)) else 'q'
            ends = array(code, [-1]) * (size + 1)
            ends[size] = stop
            for offset in range(size - 1, -1, -1):
                i = start + offset
                char = text[i]
                if escaped(text, i):
                    ends[offset] = ends[offset + 2]
                elif char == ')':
                    ends[offset] = i
                elif char == '(':
                    close = ends[offset + 1]
                    if close != -1 and close < stop and text[close] == ')':
                        ends[offset] = ends[close - start + 1]
                else:
                    ends[offset] = ends[offset + 1]
            self._start, self._stop, self._ends = start, stop, ends
        end = self._ends[start - self._start]
        return end if end > start else None
