"""GFM tables, task markers, strikethrough and disallowed raw HTML."""
from ...nodes import (
    HtmlBlock, HtmlInline, InlineNode, ListItem, Node, Strikethrough, Table, TableCell, TableRow,
)
from ...shared.gfm import filter_html
from ..commonmark.html import CommonMarkOutput, Parts
from ..commonmark.support import Capabilities


class GfmOutput(CommonMarkOutput):
    capabilities = Capabilities(
        containers=CommonMarkOutput.capabilities.containers + (
            Strikethrough, Table, TableRow, TableCell,
        ),
        tasks=True,
    )

    @staticmethod
    def extra_text(node: InlineNode) -> str | tuple[InlineNode, ...]:
        if isinstance(node, Strikethrough):
            return node.contents
        return CommonMarkOutput.extra_text(node)

    def raw_html(self, node: HtmlBlock | HtmlInline) -> str:
        # Also filter raw HTML from manually constructed and CommonMark ASTs.
        return filter_html(node.text)

    def task_marker(self, item: ListItem) -> str:
        if item.checked is None:
            return ''
        checked = ' checked' if item.checked else ''
        return f'<input type="checkbox" disabled{checked}{self.location(item)}> '

    def inline(self, node: InlineNode) -> Parts:
        if isinstance(node, Strikethrough):
            yield f'<s{self.location(node)}>'
            for child in node.contents:
                yield child, 0
            yield '</s>'
        else:
            yield from super().inline(node)

    def cell_alignment(self, align: str) -> str:
        return '' if align == 'none' else f' align="{align}"'

    def expand(self, node: Node, depth: int) -> Parts:
        if not isinstance(node, Table):
            yield from super().expand(node, depth)
            return
        pad = self.indent(depth)
        group = self.indent(depth + 1)
        row_pad = self.indent(depth + 2)
        cell_pad = self.indent(depth + 3)
        yield f'{pad}<table{self.location(node)}>{self.nl}'
        yield f'{group}<thead>{self.nl}'
        for index, row in enumerate(node.contents):
            if index == 1:
                yield f'{group}<tbody>{self.nl}'
            tag = 'th' if index == 0 else 'td'
            yield f'{row_pad}<tr{self.location(row)}>{self.nl}'
            for cell, align in zip(row.contents, node.alignments):
                attr = self.cell_alignment(align)
                yield f'{cell_pad}<{tag}{attr}{self.location(cell)}>'
                for child in cell.contents:
                    yield child, 0
                yield f'</{tag}>{self.nl}'
            yield f'{row_pad}</tr>{self.nl}'
            if index == 0:
                yield f'{group}</thead>{self.nl}'
        if len(node.contents) > 1:
            yield f'{group}</tbody>{self.nl}'
        yield f'{pad}</table>{self.nl}'
