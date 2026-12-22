"""VFM projection of the shared basic Markdown nodes."""
import re
from dataclasses import replace

from ...nodes import (
    Document, HardBreak, InlineNode, Link, ListBlock, ListItem, SoftBreak,
    Strikethrough, VfmFrontMatter, YamlFrontMatter,
)
from ..commonmark.html import Parts
from ..commonmark.support import Capabilities
from .metadata import VfmMetadata
from .options import VfmOptions
from ..gfm import GfmOutput


class VfmOutput(GfmOutput):
    # Keep the inherited raw-HTML restriction and GFM tagfilter even when
    # allow_raw_html is enabled. VFM's default raw HTML behavior is not safe.

    capabilities = Capabilities(
        containers=GfmOutput.capabilities.containers,
        leaves=GfmOutput.capabilities.leaves + (YamlFrontMatter, VfmFrontMatter),
        tasks=True,
    )

    def __init__(self, *, pretty: bool, line_numbers: bool, allow_raw_html: bool,
                 metadata: VfmMetadata, options: VfmOptions, full_document: bool) -> None:
        super().__init__(pretty=not metadata.boolean('disableFormatHtml', not pretty),
                         line_numbers=line_numbers, allow_raw_html=allow_raw_html)
        self.metadata = metadata
        self.options = options
        self.full_document = not metadata.boolean('partial', not full_document)
        self.hard_line_breaks = metadata.boolean('hardLineBreaks', options.hard_line_breaks)
        self.extensions = options.extensions(metadata.setting('rewriteRelativeHrefExtensions'))

    @classmethod
    def document_title(cls, document: Document) -> str | None:
        return VfmMetadata.from_document(document).title(document, cls.extra_text)

    def page(self, document: Document, title: str | None) -> Parts:
        if not self.full_document:
            yield from self.body(document, 0)
            return
        html = self.metadata.document_attributes('html', self.options.language)
        body = self.metadata.document_attributes('body')
        effective = self.metadata.title(document, self.extra_text)
        if effective is None:
            effective = title
        yield f'<!doctype html>{self.nl}<html{html}>{self.nl}'
        yield self.indent(1) + '<head>' + self.nl
        styles = self.options.style
        assert isinstance(styles, tuple)
        for element in self.metadata.head(styles, effective):
            yield self.indent(2) + element + self.nl
        yield self.indent(1) + '</head>' + self.nl
        yield self.indent(1) + f'<body{body}>' + self.nl
        yield from self.body(document, 2)
        yield self.indent(1) + '</body>' + self.nl + '</html>' + self.nl

    def _rewrite_href(self, href: str) -> str:
        if not self.extensions or href.startswith('/') or re.match(r'^[a-zA-Z][\w+.-]*:', href):
            return href
        match = re.match(r'([^?#]*)(.*)', href, re.DOTALL)
        assert match is not None
        path, tail = match.groups()
        prefix, dot, extension = path.rpartition('.')
        if dot and extension in self.extensions:
            return prefix + '.html' + tail
        return href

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
            if self.hard_line_breaks:
                yield f'<br{self.location(node)}>\n'
            else:
                yield '\n'
        elif isinstance(node, Link):
            href = self._rewrite_href(node.destination)
            yield from super().inline(node if href == node.destination
                                      else replace(node, destination=href))
        elif isinstance(node, HardBreak):
            yield f'<br{self.location(node)}>\n'
        else:
            yield from super().inline(node)
