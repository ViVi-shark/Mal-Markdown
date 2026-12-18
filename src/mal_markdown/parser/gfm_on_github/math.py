"""Recognize delimiters only. No decoding, Markdown parsing or TeX processing."""
from collections.abc import Callable, Iterator

from ...nodes import MathBlock, SourceSpan
from ..source import LineScanner, SourceLine


def _escaped(text: str, position: int) -> bool:
    cursor = position
    while cursor and text[cursor - 1] == '\\':
        cursor -= 1
    return (position - cursor) % 2 == 1


def _closed(value: str) -> bool:
    return value.endswith('$$') and not _escaped(value, len(value) - 2)


def display_math(
    line: LineScanner, upcoming: Iterator[SourceLine],
    residual: Callable[[SourceLine], SourceLine | None],
) -> MathBlock | None:
    """Look ahead within this container. Leave unmatched delimiters untouched."""
    first = line.content[2:].rstrip(' \t')
    if _closed(first):
        return MathBlock(first[:-2], source=SourceSpan(line.line.start, line.line.end))
    parts = [line.content[2:]] if first else []
    for physical in upcoming:
        rest = residual(physical)
        if rest is None:
            break
        value = rest.text.rstrip(' \t')
        if value.strip(' \t') != '$$' and value.lstrip(' \t').startswith('$$'):
            break
        if _closed(value):
            last = value[:-2]
            if last.strip(' \t'):
                parts.append(last)
            return MathBlock('\n'.join(parts), source=SourceSpan(line.line.start, physical.end))
        parts.append(rest.text)
    return None
