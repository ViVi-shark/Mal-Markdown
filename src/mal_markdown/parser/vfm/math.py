"""Indexed VFM dollar delimiters; TeX is opaque, not a secondary Markdown input."""
from bisect import bisect_left
import re

# ECMAScript's whitespace and ASCII decimal digit semantics, as in VFM 2.7.2.
SPACE = frozenset(' \t\n\r\v\f\u00a0\u1680\u2000\u2001\u2002\u2003\u2004'
                  '\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f'
                  '\u3000\ufeff')


class MathDelimiters:
    """Index valid closing runs in one pass to keep failed candidates cheap."""

    def __init__(self, text: str) -> None:
        self.inline: list[int] = []
        self.display: list[int] = []
        for match in re.finditer(r'\$+', text):
            start, end = match.span()
            size = end - start
            if not start:
                continue
            previous = text[start - 1]
            if size == 2:
                self.display.append(start)
            elif size == 1 and not (end < len(text) and text[end] in '0123456789'):
                if previous == '\\':
                    i = start - 1
                    while i >= 0 and text[i] == '\\':
                        i -= 1
                    if i >= 0 and (start - i - 1) % 2 == 0:
                        self.inline.append(start)
                elif previous not in SPACE:
                    self.inline.append(start)

    def bounds(self, text: str, start: int) -> tuple[int, int] | None:
        display = text.startswith('$$', start)
        size = 2 if display else 1
        begin = start + size
        if begin >= len(text) or text[begin] == '$':
            return None
        if not display and text[begin] in SPACE:
            return None
        ends = self.display if display else self.inline
        i = bisect_left(ends, begin + 1)
        if i == len(ends):
            return None
        return size, ends[i]
