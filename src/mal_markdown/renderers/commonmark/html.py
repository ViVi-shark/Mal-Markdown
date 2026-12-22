"""HTML5 projection with iterative traversal and block-aware formatting."""
from collections.abc import Iterator
from typing import TypeAlias

from ...nodes import (
    BlockQuote, CodeBlock, CodeSpan, Document, Emphasis, HardBreak, Heading,
    HtmlBlock, HtmlInline, Image, InlineNode, Link, ListBlock, ListItem, Node,
    Paragraph, Section, SoftBreak, StrongEmphasis, Text, ThematicBreak,
)
from .support import Capabilities
from .text import document_title, escaped, plain, url

Parts: TypeAlias = Iterator[str | tuple[Node, int]]


class CommonMarkOutput:
    capabilities = Capabilities()

    @staticmethod
    def extra_text(node: InlineNode) -> str | tuple[InlineNode, ...]:
        return ''

    @classmethod
    def document_title(cls, document: Document) -> str | None:
        return document_title(document, cls.extra_text)

    def raw_html(self, node: HtmlBlock | HtmlInline) -> str:
        return escaped(node.text) if node.tagfilter else node.text

    def task_marker(self, item: ListItem) -> str:
        return ''

    def __init__(self, *, pretty: bool, line_numbers: bool, allow_raw_html: bool) -> None:
        self.pretty = pretty
        self.nl = '\n' if pretty else ''
        self.line_numbers = line_numbers
        self.allow_raw_html = allow_raw_html

    def indent(self, depth: int) -> str:
        return '  ' * depth if self.pretty else ''

    def location(self, node: Node) -> str:
        if self.line_numbers and node.line is not None:
            return f' data-source-line="{node.line}"'
        return ''

    def page(self, document: Document, title: str | None) -> Parts:
        if title is not None:
            yield self.nl.join((
                '<!DOCTYPE html>', '<html>', self.indent(1) + '<head>',
                self.indent(2) + '<meta charset="utf-8">',
                self.indent(2) + '<meta name="viewport" content="width=device-width, '
                'initial-scale=1">',
                self.indent(2) + f'<title>{escaped(title)}</title>',
                self.indent(1) + '</head>', self.indent(1) + '<body>',
                self.indent(2) + f'<article{self.location(document)}>', '',
            ))
        yield from self.body(document, 3 if title is not None else 0)
        if title is not None:
            yield self.nl.join((self.indent(2) + '</article>', self.indent(1) + '</body>',
                                '</html>', ''))

    def body(self, document: Document, depth: int) -> Parts:
        for block in document.contents:
            yield block, depth

    def list_attributes(self, node: ListBlock) -> str:
        return ''

    def item_attributes(self, item: ListItem) -> str:
        return ''

    def paragraph_is_block(self, node: Paragraph) -> bool:
        """Profiles may project a paragraph as a non-paragraph block."""
        return False

    def item(self, item: ListItem, tight: bool, depth: int) -> Parts:
        pad = self.indent(depth)
        yield f'{pad}<li{self.item_attributes(item)}{self.location(item)}>'
        simple = (tight and len(item.contents) == 1 and isinstance(item.contents[0], Paragraph)
                  and not self.paragraph_is_block(item.contents[0]))
        multiline = bool(item.contents) and not simple and self.pretty
        if multiline:
            yield self.nl
        for index, child in enumerate(item.contents):
            marker = self.task_marker(item) if index == 0 else ''
            if (isinstance(child, Paragraph) and (tight or marker)
                    and not self.paragraph_is_block(child)):
                if multiline:
                    yield self.indent(depth + 1)
                if not tight:
                    yield f'<p{self.location(child)}>'
                if marker:
                    yield marker
                for inline in child.contents:
                    yield inline, 0
                if not tight:
                    yield '</p>'
                if multiline:
                    yield self.nl
            else:
                if marker:
                    yield self.indent(depth + 1) + marker.rstrip() + self.nl
                yield child, depth + 1
        if multiline:
            yield pad
        yield '</li>' + self.nl

    def expand(self, node: Node, depth: int) -> Parts:
        if isinstance(node, InlineNode):
            yield from self.inline(node)
            return
        attr = self.location(node)
        pad = self.indent(depth)
        if isinstance(node, HtmlBlock):
            if self.allow_raw_html:
                raw = self.raw_html(node)
                yield pad + raw
                if not raw.endswith('\n'):
                    yield self.nl
        elif isinstance(node, (Paragraph, Heading, Section)):
            if isinstance(node, Section):
                yield f'{pad}<section{attr}>{self.nl}'
            prefix = self.indent(depth + 1) if isinstance(node, Section) else pad
            tag = 'p' if isinstance(node, Paragraph) else f'h{node.level}'
            yield f'{prefix}<{tag}{attr}>'
            for inline in node.heading if isinstance(node, Section) else node.contents:
                yield inline, 0
            yield f'</{tag}>{self.nl}'
            if isinstance(node, Section):
                for block in node.contents:
                    yield block, depth + 1
                yield f'{pad}</section>{self.nl}'
        elif isinstance(node, ThematicBreak):
            yield f'{pad}<hr{attr}>{self.nl}'
        elif isinstance(node, BlockQuote):
            yield f'{pad}<blockquote{attr}>{self.nl}'
            for block in node.contents:
                yield block, depth + 1
            yield f'{pad}</blockquote>{self.nl}'
        elif isinstance(node, ListBlock):
            tag = 'ol' if node.ordered else 'ul'
            start = f' start="{node.start}"' if node.ordered and node.start != 1 else ''
            yield f'{pad}<{tag}{start}{self.list_attributes(node)}{attr}>{self.nl}'
            for item in node.contents:
                yield from self.item(item, node.tight, depth + 1)
            yield f'{pad}</{tag}>{self.nl}'
        elif isinstance(node, CodeBlock):
            info = (node.info or '').split(None, 1)
            lang = f' class="language-{escaped(info[0])}"' if info else ''
            yield f'{pad}<pre{attr}><code{lang}{attr}>'
            yield escaped(node.text)
            yield f'</code></pre>{self.nl}'
        # Unsupported blocks are handled before iteration and never expanded.

    def inline(self, node: InlineNode) -> Parts:
        attr = self.location(node)
        if isinstance(node, Text):
            yield escaped(node.text)
        elif isinstance(node, HtmlInline):
            if self.allow_raw_html:
                yield self.raw_html(node)
        elif isinstance(node, (Emphasis, StrongEmphasis)):
            tag = 'em' if isinstance(node, Emphasis) else 'strong'
            yield f'<{tag}{attr}>'
            for child in node.contents:
                yield child, 0
            yield f'</{tag}>'
        elif isinstance(node, CodeSpan):
            yield f'<code{attr}>{escaped(node.text)}</code>'
        elif isinstance(node, (Link, Image)):
            dest = url(node.destination)
            title = '' if node.title is None else f' title="{escaped(node.title)}"'
            if isinstance(node, Image):
                alt = escaped(plain(node.contents, self.extra_text))
                yield f'<img src="{dest}" alt="{alt}"{title}{attr}>'
            else:
                yield f'<a href="{dest}"{title}{attr}>'
                for child in node.contents:
                    yield child, 0
                yield '</a>'
        elif isinstance(node, HardBreak):
            yield f'<br{attr}>'
        elif isinstance(node, SoftBreak):
            yield f'<wbr{attr}>'

    def fragments(self, document: Document, title: str | None) -> Iterator[str]:
        stack = [self.page(document, title)]
        while stack:
            part = next(stack[-1], None)
            if part is None:
                stack.pop()
            elif isinstance(part, str):
                if part:
                    yield part
            else:
                stack.append(self.expand(*part))
