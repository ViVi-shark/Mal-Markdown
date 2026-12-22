"""VFM projection of the shared basic Markdown nodes."""
from ...nodes import HardBreak, InlineNode, ListBlock, ListItem, SoftBreak, Strikethrough
from ..commonmark.html import Parts
from ..gfm import GfmOutput


class VfmOutput(GfmOutput):
    # Keep the inherited raw-HTML restriction and GFM tagfilter even when
    # allow_raw_html is enabled. VFM's default raw HTML behavior is not safe.

    def list_attributes(self, node: ListBlock) -> str:
        return (' class="contains-task-list"'
                if any(item.checked is not None for item in node.contents) else '')

    def item_attributes(self, item: ListItem) -> str:
        return ' class="task-list-item"' if item.checked is not None else ''

    def task_marker(self, item: ListItem) -> str:
        if item.checked is None:
            return ''
        checked = ' checked' if item.checked else ''
        return f'<input type="checkbox"{checked} disabled{self.location(item)}> '

    def inline(self, node: InlineNode) -> Parts:
        if isinstance(node, Strikethrough):
            yield f'<del{self.location(node)}>'
            for child in node.contents:
                yield child, 0
            yield '</del>'
        elif isinstance(node, SoftBreak):
            yield '\n'
        elif isinstance(node, HardBreak):
            yield f'<br{self.location(node)}>\n'
        else:
            yield from super().inline(node)
