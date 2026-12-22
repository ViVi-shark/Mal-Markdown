"""GFM 4.10. Keep raw cells until the document reference map is complete."""
from dataclasses import dataclass, field
import re
from typing import Protocol

from ...nodes import InlineNode, Table, TableCell, TableRow

from .._syntax import FragmentKey, Segment, SyntaxRecorder
from ..context import ParseContext
from ..spec import features_for
from ..shared.blocks.base import Continuation
from ..shared.blocks.model import RawTable
from ..shared.blocks.paragraph import ParagraphRule
from ..shared.blocks.state import BlockState, Frame


class _InlineParser(Protocol):
    def _parse_fragment(self, source: str, context: ParseContext, line: int | None,
                        key: FragmentKey | None) -> tuple[InlineNode, ...]: ...


_DELIMITER = re.compile(r':?-+:?')


@dataclass(slots=True)
class _RowMap:
    """Collect candidate offsets during splitting. Commit only for an accepted row."""
    start: int
    cells: list[Segment] = field(default_factory=list)
    pipes: list[int] = field(default_factory=list)
    compressed: list[int] = field(default_factory=list)

    def cell(self, value: str, end: int) -> None:
        left = len(value) - len(value.lstrip(' \t'))
        start = self.start + end - len(value) - len(self.compressed) + left
        offsets = tuple(pos - left for pos in self.compressed)
        self.cells.append(Segment(0, len(value.strip(' \t')), start, offsets))
        self.compressed.clear()

    def commit(self, syntax: SyntaxRecorder, table: int, row: int,
               values: tuple[str, ...]) -> None:
        for pos in self.pipes:
            syntax.marker('table.pipe', self.start + pos, self.start + pos + 1)
        for column, part in enumerate(self.cells[:len(values)]):
            if part.end:
                fragment = syntax.bind((table, row, column), (part,), values[column])
                if row == 0:
                    fragment.record('table.header', 0, part.end)
                for pos in part.compressed:
                    fragment.record('escape', pos, pos + 1)


def split_row(text: str, *, positions: _RowMap | None = None) -> tuple[str, ...]:
    """Remove optional outside pipes and one escape from each escaped pipe."""
    if positions is not None:
        positions.start += len(text) - len(text.lstrip(' \t'))
    text = text.strip(' \t')
    cells = []
    cell: list[str] = []
    escapes = 0
    boundary = False
    for i, ch in enumerate(text):
        boundary = ch == '|' and escapes % 2 == 0
        if boundary:
            if positions is not None:
                positions.pipes.append(i)
            if i:
                value = ''.join(cell)
                cells.append(value.strip(' \t'))
                if positions is not None:
                    positions.cell(value, i)
            cell.clear()
        else:
            if ch == '|':
                cell.pop()
                if positions is not None:
                    positions.compressed.append(len(cell))
            cell.append(ch)
        escapes = escapes + 1 if ch == '\\' else 0
    if not boundary or not cells:
        value = ''.join(cell)
        cells.append(value.strip(' \t'))
        if positions is not None:
            positions.cell(value, len(text))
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
        if features_for(context.spec).vfm_rules and (
                '|' not in delimiter[1:] or '|' not in frame.lines[-1][1:]):
            return False
        columns = split_row(delimiter)
        if not all(_DELIMITER.fullmatch(c) for c in columns):
            return False
        start = frame.line_starts[-1]
        syntax = context._syntax
        positions = _RowMap(syntax.content_starts[start]) if syntax is not None else None
        header = split_row(frame.lines[-1], positions=positions)
        if len(header) != len(columns):
            return False
        if syntax is not None and positions is not None:
            positions.commit(syntax, start, 0, header)
            pos = syntax.content_start(state.line)
            syntax.marker('table.delimiter', pos, pos + len(delimiter.rstrip(' \t')))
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
        if features_for(context.spec).vfm_rules and '|' not in state.line.content[1:]:
            return Continuation.NO_MATCH
        width = len(frame.alignments)
        syntax = context._syntax
        positions = _RowMap(syntax.content_start(state.line)) if syntax is not None else None
        row = split_row(state.line.content, positions=positions)[:width]
        if syntax is not None and positions is not None:
            positions.commit(syntax, frame.start, len(frame.rows), row)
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
        cells = []
        for column, cell in enumerate(row):
            key = (raw.source.start, index, column) if context._syntax is not None else None
            contents = inlines._parse_fragment(cell, context, line, key) if cell else ()
            cells.append(TableCell(contents, line=line))
        rows.append(TableRow(tuple(cells), line=line))
    return Table(alignments=raw.alignments, contents=tuple(rows), source=raw.source,
                 line=raw.line)
