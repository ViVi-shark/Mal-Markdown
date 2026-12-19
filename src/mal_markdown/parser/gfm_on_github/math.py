"""Recognize delimiters only. No decoding, Markdown parsing or TeX processing."""
from collections.abc import Callable, Iterator

from ...nodes import MathBlock, SourceSpan
from .._syntax import SyntaxRecorder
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
    syntax: SyntaxRecorder | None = None,
) -> MathBlock | None:
    """Look ahead within this container. Leave unmatched delimiters untouched."""
    first = line.content[2:].rstrip(' \t')
    # The caller rolls back these captures together with speculative quote
    # prefixes when the matching delimiter cannot be found.
    if syntax is not None:
        start = syntax.content_start(line)
        syntax.marker('math', start, start + 2)
        end = start + 2 + len(first)
        if _closed(first):
            syntax.content('math.block', start + 2, end - 2)
            syntax.marker('math', end - 2, end)
        elif first:
            syntax.content('math.block', start + 2, start + len(line.content))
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
            if syntax is not None:
                scanner = LineScanner(rest)
                end = syntax.original(rest.start) + len(scanner.raw_text.rstrip(' \t'))
                if last.strip(' \t'):
                    syntax.content('math.block', syntax.original(rest.start) + rest.text_offset,
                                   end - 2)
                syntax.marker('math', end - 2, end)
            if last.strip(' \t'):
                parts.append(last)
            return MathBlock('\n'.join(parts), source=SourceSpan(line.line.start, physical.end))
        if syntax is not None:
            syntax.literal('math.block', LineScanner(rest))
        parts.append(rest.text)
    return None
