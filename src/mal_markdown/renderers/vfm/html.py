"""VFM projection of the shared basic Markdown nodes."""
import re

from ...nodes import (
    CodeBlock, CodeSpan, Document, Emphasis, HardBreak, Heading, HtmlBlock, HtmlInline,
    Image, InlineNode, Link, ListBlock, ListItem, Node, Ruby, Section, SoftBreak, StrongEmphasis,
    Strikethrough, VfmYamlFrontMatter, GitHubYamlFrontMatter,
)
from ..commonmark.html import Parts
from ..commonmark.support import Capabilities
from .metadata import VfmMetadata, attrs
from .options import VfmOptions, VfmSafetyOptions
from ..commonmark.text import escaped, plain
from ..gfm import GfmOutput


class VfmOutput(GfmOutput):

    capabilities = Capabilities(
        containers=GfmOutput.capabilities.containers + (Ruby,),
        leaves=GfmOutput.capabilities.leaves + (GitHubYamlFrontMatter, VfmYamlFrontMatter),
        tasks=True, attributes=True,
    )

    def __init__(self, *, pretty: bool, line_numbers: bool, allow_raw_html: bool,
                 metadata: VfmMetadata, options: VfmOptions, safety: VfmSafetyOptions,
                 full_document: bool) -> None:
        super().__init__(pretty=not metadata.boolean('disableFormatHtml', not pretty),
                         line_numbers=line_numbers, allow_raw_html=allow_raw_html)
        self.metadata = metadata
        self.options = options
        self.safety = safety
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
        html = self.metadata.document_attributes('html', self.safety, self.options.language)
        body = self.metadata.document_attributes('body', self.safety)
        effective = self.metadata.title(document, self.extra_text)
        if effective is None:
            effective = title
        yield f'<!doctype html>{self.nl}<html{html}>{self.nl}'
        yield self.indent(1) + '<head>' + self.nl
        styles = self.options.style
        assert isinstance(styles, tuple)
        for element in self.metadata.head(styles, effective, self.safety):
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

    @staticmethod
    def extra_text(node: InlineNode) -> str | tuple[InlineNode, ...]:
        return node.contents if isinstance(node, Ruby) else GfmOutput.extra_text(node)

    def raw_html(self, node: HtmlBlock | HtmlInline) -> str:
        if self.safety.allow_unfiltered_raw_html:
            return node.text
        return super().raw_html(node)

    def expand(self, node: Node, depth: int) -> Parts:
        if isinstance(node, (Heading, Section)):
            pad = self.indent(depth)
            if isinstance(node, Section):
                yield f'{pad}<section class="level{node.level}"{self.location(node)}>{self.nl}'
            prefix = self.indent(depth + 1) if isinstance(node, Section) else pad
            properties = node.heading_attributes if isinstance(node, Section) else node.attributes
            tag = f'h{node.level}'
            markup = attrs(tag, properties, self.safety, markdown=True)
            yield f'{prefix}<{tag}{markup}{self.location(node)}>'
            for child in node.heading if isinstance(node, Section) else node.contents:
                yield child, 0
            yield f'</{tag}>{self.nl}'
            if isinstance(node, Section):
                for block in node.contents:
                    yield block, depth + 1
                yield f'{pad}</section>{self.nl}'
        elif isinstance(node, CodeBlock) and node.attributes:
            info = (node.info or '').split(None, 1)
            properties = {'class': 'language-' + info[0]} if info else {}
            for key, value in node.attributes.items():
                if key == 'class' and 'class' in properties:
                    properties[key] += ' ' + value
                else:
                    properties[key] = value
            markup = attrs('code', properties, self.safety, markdown=True)
            pre = attrs('pre', {'class': 'language-' + info[0]} if info else {},
                        self.safety, markdown=True)
            loc = self.location(node)
            yield f'{self.indent(depth)}<pre{pre}{loc}><code{markup}{loc}>'
            yield escaped(node.text.removesuffix("\n"))
            yield f'</code></pre>{self.nl}'
        else:
            yield from super().expand(node, depth)

    def inline(self, node: InlineNode) -> Parts:
        loc = self.location(node)
        if isinstance(node, Ruby):
            yield f'<ruby{loc}>'
            for child in node.contents:
                yield child, 0
            yield f'<rt>{escaped(node.reading)}</rt></ruby>'
        elif isinstance(node, (Emphasis, StrongEmphasis, Strikethrough, CodeSpan)):
            tag = ('em' if isinstance(node, Emphasis) else 'strong'
                   if isinstance(node, StrongEmphasis) else 'del'
                   if isinstance(node, Strikethrough) else 'code')
            markup = attrs(tag, node.attributes, self.safety, markdown=True)
            yield f'<{tag}{markup}{loc}>'
            if isinstance(node, CodeSpan):
                yield escaped(node.text)
            else:
                for child in node.contents:
                    yield child, 0
            yield f'</{tag}>'
        elif isinstance(node, (Link, Image)):
            tag = 'a' if isinstance(node, Link) else 'img'
            dest_key = 'href' if isinstance(node, Link) else 'src'
            properties = {dest_key: node.destination}
            if isinstance(node, Image):
                properties['alt'] = plain(node.contents, self.extra_text)
            if node.title is not None:
                properties['title'] = node.title
            properties.update(node.attributes)
            if isinstance(node, Link):
                properties['href'] = self._rewrite_href(properties['href'])
            markup = attrs(tag, properties, self.safety, markdown=True)
            yield f'<{tag}{markup}{loc}>'
            if isinstance(node, Link):
                for child in node.contents:
                    yield child, 0
                yield '</a>'
        elif isinstance(node, SoftBreak):
            yield f'<br{loc}>\n' if self.hard_line_breaks else '\n'
        elif isinstance(node, HardBreak):
            yield f'<br{loc}>\n'
        else:
            yield from super().inline(node)
