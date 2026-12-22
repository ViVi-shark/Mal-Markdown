"""VFM projection of the shared basic Markdown nodes."""
import re
from collections.abc import Mapping

from ...nodes import (
    CodeBlock, CodeSpan, Document, Emphasis, HardBreak, Heading, HtmlBlock, HtmlInline,
    Image, InlineNode, Link, ListBlock, ListItem, Node, Paragraph, Ruby, Section, SoftBreak,
    StrongEmphasis,
    Strikethrough, Text, VfmYamlFrontMatter, GitHubYamlFrontMatter,
)
from ..commonmark.html import Parts
from ..commonmark.support import Capabilities
from .metadata import VfmMetadata, attrs
from .options import (
    VfmOptions, VfmSafetyOptions, choice, IMG_FIGCAPTION_ORDERS,
    CAPTIONLESS_IMAGE_POLICIES, TABLE_CELL_POLICIES,
)
from ...nodes.vfm import lone_image_index
from ..commonmark.text import escaped, plain
from ..gfm import GfmOutput


class VfmOutput(GfmOutput):

    capabilities = Capabilities(
        containers=GfmOutput.capabilities.containers + (Ruby,),
        leaves=GfmOutput.capabilities.leaves + (GitHubYamlFrontMatter, VfmYamlFrontMatter),
        tasks=True, attributes=True, figure_metadata=True,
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
        self.img_figcaption_order = choice(metadata.setting('imgFigcaptionOrder'),
                                           IMG_FIGCAPTION_ORDERS, options.img_figcaption_order)
        self.assign_id_to_figcaption = metadata.boolean('assignIdToFigcaption',
                                                       options.assign_id_to_figcaption)
        self.captionless_image_policy = choice(metadata.setting('captionlessImagePolicy'),
                                               CAPTIONLESS_IMAGE_POLICIES,
                                               options.captionless_image_policy)
        self.parse_figcaption_as_inline = metadata.boolean('parseFigcaptionAsInline',
                                                            options.parse_figcaption_as_inline)
        table = metadata.setting('table')
        self.table_cell = choice(table.get('cell') if isinstance(table, Mapping) else None,
                                 TABLE_CELL_POLICIES, options.table_cell)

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
        elif isinstance(node, CodeBlock):
            yield from self.code_block(node, depth)
        elif isinstance(node, Paragraph) and self.paragraph_is_block(node):
            yield from self.figure(node, depth)
        else:
            yield from super().expand(node, depth)

    def cell_alignment(self, align: str) -> str:
        if align == 'none':
            return ''
        if self.table_cell == 'align-class':
            return f' class="table-align-{align}"'
        if self.table_cell == 'align-style':
            # This CSS value is generated from the validated AST alignment
            # enum, not taken from Markdown attributes or YAML arbitrary CSS.
            return f' style="text-align: {align}"'
        return super().cell_alignment(align)

    def _alt(self, image: Image) -> str:
        return image.alt_text if image.alt_text is not None else plain(image.contents,
                                                                       self.extra_text)

    def image_properties(self, node: Image) -> dict[str, str]:
        properties = {'src': node.destination}
        alt = self._alt(node)
        if alt:
            properties['alt'] = alt
        if node.title is not None:
            properties['title'] = node.title
        properties.update(node.attributes)
        return properties

    def paragraph_is_block(self, node: Paragraph) -> bool:
        index = lone_image_index(node.contents)
        if index is None:
            return False
        image = node.contents[index]
        assert isinstance(image, Image)
        return bool(self._alt(image)) or self.captionless_image_policy != 'paragraph'

    def accessible_caption(self, nodes: tuple[InlineNode, ...]) -> str:
        """Compute a plain name for generated inline nodes without executing HTML."""
        stack: list[InlineNode | str] = list(reversed(nodes))
        parts: list[str] = []
        while stack:
            node = stack.pop()
            if isinstance(node, str):
                parts.append(node)
                continue
            properties = {key.lower(): value for key, value in
                          getattr(node, 'attributes', {}).items()}
            if properties.get('aria-hidden') == 'true' or (
                    'hidden' in properties and properties['hidden'] not in ('false', '0')):
                continue
            if properties.get('aria-label'):
                parts.append(properties['aria-label'])
            elif isinstance(node, (Text, CodeSpan)):
                parts.append(node.text)
            elif isinstance(node, Image):
                parts.append(self.image_properties(node).get('alt', ''))
            elif isinstance(node, Ruby):
                stack.append(node.reading)
                stack.extend(reversed(node.contents))
            elif isinstance(node, (Link, Emphasis, StrongEmphasis, Strikethrough)):
                stack.extend(reversed(node.contents))
            elif isinstance(node, (HardBreak, SoftBreak)):
                # VFM inserts a linefeed after an emitted br.
                parts.append('\n')
        return ''.join(parts)

    def figure(self, node: Paragraph, depth: int) -> Parts:
        index = lone_image_index(node.contents)
        assert index is not None
        image = node.contents[index]
        assert isinstance(image, Image)
        raw_caption = self._alt(image)
        has_caption = bool(raw_caption)
        emit_caption = has_caption or self.captionless_image_policy == 'figure-with-figcaption'
        properties = self.image_properties(image)
        caption_props: dict[str, str] = {}
        if not has_caption or image.attributes.get('alt', raw_caption) == raw_caption:
            caption_props['aria-hidden'] = 'true'
        if emit_caption and self.assign_id_to_figcaption and properties.get('id'):
            caption_props['id'] = properties.pop('id')
        # A VFM-parsed image keeps the decoded literal and the independently
        # parsed caption. For a manually built/non-VFM AST, use its inline
        # description if that is the only form available.
        content = image.caption_contents
        if content is None and image.alt_text is None:
            content = image.contents
        reparsed = self.parse_figcaption_as_inline and bool(content)
        if emit_caption and self.parse_figcaption_as_inline:
            properties['alt'] = (self.accessible_caption(content or ()) if reparsed
                                 else raw_caption)
        pad = self.indent(depth)
        inner = self.indent(depth + 1)
        yield f'{pad}<figure{self.location(node)}>{self.nl}'

        def caption() -> Parts:
            markup = attrs('figcaption', caption_props, self.safety, markdown=True)
            yield f'{inner}<figcaption{markup}{self.location(image)}>'
            if reparsed:
                for child in content or ():
                    yield child, 0
            else:
                yield escaped(raw_caption)
            yield '</figcaption>' + self.nl

        if emit_caption and self.img_figcaption_order == 'figcaption-img':
            yield from caption()
        yield inner
        for offset, child in enumerate(node.contents):
            if offset == index:
                markup = attrs('img', properties, self.safety, markdown=True)
                yield f'<img{markup}{self.location(image)}>'
            else:
                yield child, 0
        yield self.nl
        if emit_caption and self.img_figcaption_order == 'img-figcaption':
            yield from caption()
        yield f'{pad}</figure>{self.nl}'

    def code_block(self, node: CodeBlock, depth: int) -> Parts:
        info = (node.info or '').split(None, 1)
        language = node.language or (info[0] if info else 'text')
        lang = 'language-' + language
        properties = dict(node.attributes)
        properties['class'] = lang + (' ' + properties['class'] if properties.get('class') else '')
        caption_props: dict[str, str] = {}
        if node.caption and self.assign_id_to_figcaption and properties.get('id'):
            caption_props['id'] = properties.pop('id')
        loc = self.location(node)
        wrapper = attrs('pre', {'class': lang}, self.safety, markdown=True)
        if node.caption:
            yield f'{self.indent(depth)}<figure{wrapper}{loc}>{self.nl}'
            depth += 1
            caption = attrs('figcaption', caption_props, self.safety, markdown=True)
            yield f'{self.indent(depth)}<figcaption{caption}{loc}>'
            yield escaped(node.caption)
            yield '</figcaption>' + self.nl
        markup = attrs('code', properties, self.safety, markdown=True, code=True)
        yield f'{self.indent(depth)}<pre{wrapper}{loc}><code{markup}{loc}>'
        yield escaped(node.text.removesuffix('\n'))
        yield f'</code></pre>{self.nl}'
        if node.caption:
            yield f'{self.indent(depth - 1)}</figure>{self.nl}'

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
        elif isinstance(node, Image):
            markup = attrs('img', self.image_properties(node), self.safety, markdown=True)
            yield f'<img{markup}{loc}>'
        elif isinstance(node, Link):
            properties = {'href': node.destination}
            if node.title is not None:
                properties['title'] = node.title
            properties.update(node.attributes)
            properties['href'] = self._rewrite_href(properties['href'])
            markup = attrs('a', properties, self.safety, markdown=True)
            yield f'<a{markup}{loc}>'
            for child in node.contents:
                yield child, 0
            yield '</a>'
        elif isinstance(node, SoftBreak):
            yield f'<br{loc}>\n' if self.hard_line_breaks else '\n'
        elif isinstance(node, HardBreak):
            yield f'<br{loc}>\n'
        else:
            yield from super().inline(node)
