"""GFM 4.10. Keep raw cells until the document reference map is complete."""
from dataclasses import dataclass, field
import re
from typing import Protocol

from ...nodes import InlineNode, Table, TableCell, TableRow

from ..context import ParseContext
from ..shared.blocks.base import Continuation
from ..shared.blocks.model import RawTable
from ..shared.blocks.paragraph import ParagraphRule
from ..shared.blocks.state import BlockState, Frame


class _InlineParser(Protocol):
    def parse_at(self, source: str, context: ParseContext,
                 line: int | None) -> tuple[InlineNode, ...]: ...


_DELIMITER = re.compile(r':?-+:?')


def split_row(text: str) -> tuple[str, ...]:
    """Remove optional outside pipes and one escape from each escaped pipe."""
    text = text.strip(' \t')
    cells = []
    cell: list[str] = []
    escapes = 0
    boundary = False
    for i, ch in enumerate(text):
        boundary = ch == '|' and escapes % 2 == 0
        if boundary:
            if i:
                cells.append(''.join(cell).strip(' \t'))
            cell.clear()
        else:
            if ch == '|':
                cell.pop()
            cell.append(ch)
        escapes = escapes + 1 if ch == '\\' else 0
    if not boundary or not cells:
        cells.append(''.join(cell).strip(' \t'))
    return tuple(cells)


def _alignment(value: str) -> str:
    if value.startswith(':'):
        return 'center' if value.endswith(':') else 'left'
    return 'right' if value.endswith(':') else 'none'


@dataclass(slots=True)
class TableFrame(Frame):
    alignments: tuple[str, ...] = ()
    rows: list[tuple[str, ...]] = field(default_factory=list)


class TableRule:
    """Reclassify a header at the end of an open paragraph."""

    def try_start(self, state: BlockState, context: ParseContext) -> bool:
        frame = state.frame
        if frame is None or not frame.lines or state.line.indent >= 4:
            return False
        delimiter = state.line.content
        if not delimiter.startswith(('|', ':', '-')) or '-' not in delimiter:
            return False
        columns = split_row(delimiter)
        if not all(_DELIMITER.fullmatch(c) for c in columns):
            return False
        header = split_row(frame.lines[-1])
        if len(header) != len(columns):
            return False
        start = frame.line_starts[-1]
        if len(frame.lines) > 1:
            frame.lines.pop()
            frame.line_starts.pop()
            frame.end = start
            ParagraphRule().finalize(state, frame, context)
            state.on_start()
        state.rule = self
        state.frame = TableFrame(start, frame.end,
                                 alignments=tuple(map(_alignment, columns)), rows=[header])
        state.consume()
        return True

    def try_continue(self, state: BlockState, frame: Frame, context: ParseContext) -> Continuation:
        assert isinstance(frame, TableFrame)
        width = len(frame.alignments)
        row = split_row(state.line.content)[:width]
        frame.rows.append(row + ('',) * (width - len(row)))
        state.consume()
        return Continuation.CONTINUE

    def finalize(self, state: BlockState, frame: Frame, context: ParseContext) -> None:
        assert isinstance(frame, TableFrame)
        state.blocks.append(RawTable(frame.alignments, tuple(frame.rows), frame.span))


def resolve_table(raw: RawTable, inlines: _InlineParser, context: ParseContext) -> Table:
    """Resolve references and inline syntax using the same parser as paragraphs."""
    rows: list[TableRow] = []
    for index, row in enumerate(raw.rows):
        # The delimiter occupies the line between the header and the body.
        line = None if raw.line is None else raw.line + index + int(index > 0)
        cells = tuple(TableCell(inlines.parse_at(cell, context, line) if cell else (),
                                line=line) for cell in row)
        rows.append(TableRow(cells, line=line))
    return Table(alignments=raw.alignments, contents=tuple(rows), source=raw.source,
                 line=raw.line)
