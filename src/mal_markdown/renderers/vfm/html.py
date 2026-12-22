"""VFM projection of the shared basic Markdown nodes."""
import re
from collections.abc import Mapping

from ...shared.html_tags import OPEN_TAG
from ...nodes import (
    BlockNode, CodeBlock, CodeSpan, DisplayMath, Document, Emphasis, FootnoteDefinition,
    FootnoteDefinitionPosition, FootnoteReference, HardBreak, Heading, HtmlBlock, HtmlInline,
    Image, InlineFootnote, InlineMath, InlineNode, Link, ListBlock, ListItem, MathBlock, Node,
    Paragraph, Ruby, Section, Shortcode,
    SoftBreak,
    StrongEmphasis,
    Strikethrough, Text, VfmYamlFrontMatter, GitHubYamlFrontMatter,
)
from ..commonmark.html import Parts
from ..gfm_on_github.math import MathRenderer, code_math
from ...nodes.base import require_string
from ..commonmark.support import Capabilities
from .metadata import VfmMetadata, attrs
from .footnotes import FootnotePlan, Call, Note, NoteCall
from .footnote_options import effective_footnote_option, customize
from .options import (
    VfmOptions, choice, IMG_FIGCAPTION_ORDERS,
    CAPTIONLESS_IMAGE_POLICIES, TABLE_CELL_POLICIES,
)
from .safety import VfmSafetyOverrides
from ...nodes.vfm import lone_image_index
from ..commonmark.text import escaped, plain
from ..gfm import GfmOutput


class VfmOutput(GfmOutput):

    capabilities = Capabilities(
        containers=GfmOutput.capabilities.containers + (Ruby, FootnoteDefinition, InlineFootnote),
        leaves=GfmOutput.capabilities.leaves + (GitHubYamlFrontMatter, VfmYamlFrontMatter,
                                                FootnoteReference, FootnoteDefinitionPosition,
                                                DisplayMath, InlineMath, MathBlock, Shortcode),
        tasks=True, attributes=True, figure_metadata=True,
    )

    def __init__(self, *, pretty: bool, line_numbers: bool, allow_raw_html: bool,
                 metadata: VfmMetadata, options: VfmOptions, safety: VfmSafetyOverrides,
                 full_document: bool, math_renderer: MathRenderer = code_math) -> None:
        super().__init__(pretty=not metadata.boolean('disableFormatHtml', not pretty),
                         line_numbers=line_numbers, allow_raw_html=allow_raw_html)
        self.metadata = metadata
        self.options = options
        self.safety = safety
        self.footnote_config = effective_footnote_option(metadata.setting('footnote'),
                                                        options.footnote)
        self.footnotes: FootnotePlan | None = None
        self.link_notes: list[NoteCall] | None = None
        self.full_document = not metadata.boolean('partial', not full_document)
        self.math_enabled = metadata.boolean("math", options.math)
        self.math_renderer = math_renderer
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

    def body(self, document: Document, depth: int) -> Parts:
        self.footnotes = FootnotePlan(document, self.footnote_config.mode, self.figure_caption)
        yield from super().body(document, depth)
        if self.footnote_config.mode == 'pandoc':
            yield from self.endnotes(depth)
        elif self.footnote_config.mode == 'dpub':
            yield from self.asides(self.footnotes.trailing, depth)

    def figure_caption(self, node: Paragraph) -> tuple[InlineNode, ...] | None:
        """Only the caption branch actually emitted by the figure renderer."""
        if not self.paragraph_is_block(node):
            return None
        index = lone_image_index(node.contents)
        assert index is not None
        image = node.contents[index]
        assert isinstance(image, Image)
        if not self.parse_figcaption_as_inline:
            return ()
        if image.caption_contents is not None:
            return image.caption_contents
        return image.contents if image.alt_text is None else ()

    def call_properties(self, call: Call, node: NoteCall) -> dict[str, str]:
        note = call.note
        if self.footnote_config.mode == 'gcpm':
            if call.ordinal:
                return customize({'href': '#fn-' + note.key,
                                  'class': 'footnote-duplicated-call', 'role': 'doc-noteref'},
                                 self.footnote_config.duplicated_call)
            properties = {'class': 'footnote'} if self.footnote_config.body is None else {}
            properties.update({'id': 'fn-' + note.key, 'role': 'doc-footnote'})
            return customize(properties, self.footnote_config.body)
        if not call.numbered:
            properties = {'href': '#fn-' + note.key, 'class': 'footnote-ref'}
            if isinstance(node, FootnoteReference):
                properties.update(node.attributes)
            return properties
        properties = {'id': call.call_id, 'href': '#' + note.endnote_id,
                      'class': 'footnote-ref', 'role': 'doc-noteref'}
        return customize(properties, self.footnote_config.call)

    def footnote_call(self, node: NoteCall) -> Parts:
        assert self.footnotes is not None
        call = self.footnotes.call(node, consume=True)
        if call is None:
            return  # Undefined calls disappear in DPUB/GCPM.
        note = call.note
        loc = self.location(node)
        properties = self.call_properties(call, node)
        if self.footnote_config.mode == 'gcpm' and not call.ordinal:
            markup = attrs('span', properties, self.safety, markdown=True, allow_events=True)
            yield f'<span{markup}{loc}>'
            for child in note.inline_body():
                yield child, 0
            yield '</span>'
        else:
            # Markdown call attributes follow the ordinary Markdown safety
            # rules; declarative DPUB/GCPM customizers may opt in to events.
            markup = attrs('a', properties, self.safety, markdown=True,
                           allow_events=self.footnote_config.mode != 'pandoc')
            if not call.numbered:
                yield f'<sup id="{escaped(call.call_id)}"{loc}><a{markup}>'
                yield escaped(note.key)
                yield '</a></sup>'
            else:
                yield f'<a{markup}{loc}>'
                if self.footnote_config.mode != 'gcpm':
                    yield f'<sup>{note.number}</sup>'
                yield '</a>'

    def backlink(self, note: Note, ordinal: int = 0, *, dpub: bool = False) -> str:
        if not note.number:
            properties = {'href': '#fnref-' + note.key, 'class': 'footnote-backref'}
        else:
            suffix = f'-{ordinal}' if ordinal else ''
            properties = {'href': f'#fnref{note.number}{suffix}', 'class': 'footnote-back',
                          'role': 'doc-backlink'}
        markup = attrs('a', properties, self.safety, markdown=True)
        text = f'<sup>{note.number}</sup>' if dpub else '↩'
        return f'<a{markup}>{text}</a>'

    def asides(self, notes: list[Note], depth: int) -> Parts:
        assert self.footnotes is not None
        # Inline notes nested inside an aside are placed after it, not inside
        # the footnote call anchor. Use an iterative insertion stack.
        stack = list(reversed(notes))
        while stack:
            note = stack.pop()
            properties = customize({'id': note.endnote_id, 'class': 'footnote',
                                    'role': 'doc-footnote'}, self.footnote_config.body)
            markup = attrs('aside', properties, self.safety, markdown=True, allow_events=True)
            loc = self.location(note.origin) if note.origin is not None else ''
            yield f'{self.indent(depth)}<aside{markup}{loc}>'
            yield self.backlink(note, dpub=True)
            for child in note.inline_body():
                yield child, depth + 1 if isinstance(child, BlockNode) else 0
            yield f'</aside>{self.nl}'
            stack.extend(reversed(self.footnotes.after.get(id(note), ())))

    def asides_after(self, anchor: int, depth: int) -> Parts:
        if self.footnote_config.mode == 'dpub' and self.footnotes is not None:
            yield from self.asides(self.footnotes.after.get(anchor, []), depth)

    def endnotes(self, depth: int) -> Parts:
        assert self.footnotes is not None
        if not self.footnotes.endnotes:
            return
        pad, inner, item = (self.indent(depth + i) for i in range(3))
        yield f'{pad}<section class="footnotes" role="doc-endnotes">{self.nl}'
        yield f'{inner}<hr>{self.nl}{inner}<ol>{self.nl}'
        for note in self.footnotes.endnotes:
            loc = self.location(note.origin) if note.origin is not None else ''
            props = {'id': note.endnote_id}
            if note.number:
                props['role'] = 'doc-endnote'
            markup = attrs('li', props, self.safety, markdown=True)
            yield f'{item}<li{markup}{loc}>'
            body = note.body()
            if note.inline is not None or not body:
                for child in body:
                    yield child, 0
                yield self.backlink(note)
            elif len(body) == 1 and isinstance(body[0], Paragraph):
                for child in body[0].contents:
                    yield child, 0
                yield self.backlink(note)
            else:
                yield self.nl
                tail = body[-1]
                for child in body[:-1] if isinstance(tail, Paragraph) else body:
                    yield child, depth + 3
                yield self.indent(depth + 3) + '<p>'
                if isinstance(tail, Paragraph):
                    for child in tail.contents:
                        yield child, 0
                yield self.backlink(note) + '</p>' + self.nl
                yield item
            for ordinal in range(1, note.calls):
                yield self.backlink(note, ordinal)
            yield f'</li>{self.nl}'
        yield f'{inner}</ol>{self.nl}{pad}</section>{self.nl}'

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
    def formula_source(node: InlineMath | DisplayMath | MathBlock) -> str:
        marker = '$' if isinstance(node, InlineMath) else '$$'
        return marker + node.text + marker

    @staticmethod
    def formula_text(node: InlineMath | DisplayMath | MathBlock) -> str:
        if isinstance(node, InlineMath):
            return '\\(' + node.text + '\\)'
        return VfmOutput.formula_source(node)

    @staticmethod
    def extra_text(node: InlineNode) -> str | tuple[InlineNode, ...]:
        if isinstance(node, (InlineMath, DisplayMath)):
            # Metadata reads the heading before the VFM math transform.
            return VfmOutput.formula_source(node)
        return node.contents if isinstance(node, Ruby) else GfmOutput.extra_text(node)

    def math(self, node: InlineMath | DisplayMath | MathBlock) -> str:
        if not self.math_enabled:
            return escaped(self.formula_source(node))
        if self.math_renderer is not code_math:
            markup = self.math_renderer(node.text, display=not isinstance(node, InlineMath),
                                        line=node.line if self.line_numbers else None)
            require_string(markup, 'math_renderer result')
            return markup
        # Native VFM's source-only MathJax markup is inert, absent a script.
        # Never load or insert MathJax or turn TeX into MathML automatically.
        mode = 'inline' if isinstance(node, InlineMath) else 'display'
        loc = self.location(node)
        return (f'<span class="math {mode}" data-math-typeset="true"{loc}>'
                + escaped(self.formula_text(node)) + '</span>')

    def raw_html(self, node: HtmlBlock | HtmlInline) -> str:
        html = node.text if self.safety.allow_unfiltered_raw_html else super().raw_html(node)
        # VFM parses the HTML fragment before serializing it. A pre start
        # tag consumes exactly one leading LF, leaving the AST untouched.
        if isinstance(node, HtmlBlock) and re.match(r'^[ \t]*<pre(?=[ \t>])', html, re.I):
            tag = re.match(rf'[ \t]*{OPEN_TAG}', html)
            if tag and html.startswith('\n', tag.end()):
                html = html[:tag.end()] + html[tag.end() + 1:]
        return html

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
                yield from self.asides_after(id(node), depth + 1)
                for block in node.contents:
                    yield block, depth + 1
                yield f'{pad}</section>{self.nl}'
        elif isinstance(node, FootnoteDefinitionPosition):
            if self.footnotes is not None and self.footnote_config.mode == 'dpub':
                note = self.footnotes.placements.get(id(node))
                if note is not None:
                    yield from self.asides([note], depth)
        elif isinstance(node, Shortcode):
            if node.identifier == 'toc':
                yield f'{self.indent(depth)}<div{self.location(node)}></div>{self.nl}'
        elif isinstance(node, MathBlock):
            markup = self.math(node)
            if self.math_renderer is code_math or not self.math_enabled:
                yield f'{self.indent(depth)}<p>{markup}</p>{self.nl}'
            else:
                yield f'{self.indent(depth)}{markup}{self.nl}'
        elif isinstance(node, CodeBlock):
            yield from self.code_block(node, depth)
        elif isinstance(node, Paragraph) and self.paragraph_is_block(node):
            yield from self.figure(node, depth)
        else:
            yield from super().expand(node, depth)
        if not isinstance(node, Section):
            yield from self.asides_after(id(node), depth)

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
        stack: list[Node | str] = list(reversed(nodes))
        parts: list[str] = []
        preview_counts: dict[int, int] = {}
        while stack:
            node = stack.pop()
            if isinstance(node, str):
                parts.append(node)
                continue
            if isinstance(node, (FootnoteReference, InlineFootnote)):
                offset = preview_counts.get(id(node), 0)
                preview_counts[id(node)] = offset + 1
                call = (self.footnotes.call(node, offset=offset)
                        if self.footnotes is not None else None)
                if call is None:
                    continue
                properties = self.call_properties(call, node)
                if properties.get('aria-hidden') == 'true':
                    continue
                if properties.get('aria-label'):
                    parts.append(properties['aria-label'])
                elif self.footnote_config.mode == 'pandoc':
                    # Upstream derives alt before renumbering the original labels.
                    parts.append(call.note.key)
                elif self.footnote_config.mode == 'dpub':
                    parts.append(str(call.note.number))
                elif not call.ordinal:
                    stack.extend(reversed(call.note.inline_body()))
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
            elif isinstance(node, (InlineMath, DisplayMath, MathBlock)):
                parts.append(self.formula_text(node) if self.math_enabled
                             else self.formula_source(node))
            elif isinstance(node, Image):
                parts.append(self.image_properties(node).get('alt', ''))
            elif isinstance(node, Ruby):
                stack.append(node.reading)
                stack.extend(reversed(node.contents))
            elif isinstance(node, (Link, Emphasis, StrongEmphasis, Strikethrough)):
                stack.extend(reversed(node.contents))
            elif isinstance(node, BlockNode):
                stack.extend(reversed(getattr(node, 'contents', ())))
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
        content = self.figure_caption(node)
        reparsed = bool(content)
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
        markup = attrs('code', properties, self.safety, markdown=True, allow_events=True)
        yield f'{self.indent(depth)}<pre{wrapper}{loc}><code{markup}{loc}>'
        yield escaped(node.text.removesuffix('\n'))
        yield f'</code></pre>{self.nl}'
        if node.caption:
            yield f'{self.indent(depth - 1)}</figure>{self.nl}'

    def inline(self, node: InlineNode) -> Parts:
        loc = self.location(node)
        if isinstance(node, (FootnoteReference, InlineFootnote)):
            if self.link_notes is None:
                yield from self.footnote_call(node)
            else:
                self.link_notes.append(node)
        elif isinstance(node, (InlineMath, DisplayMath)):
            yield self.math(node)
        elif isinstance(node, Ruby):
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
            outer_link = self.link_notes is None
            if outer_link:
                self.link_notes = []
            yield f'<a{markup}{loc}>'
            for child in node.contents:
                yield child, 0
            yield '</a>'
            if outer_link:
                deferred = self.link_notes
                self.link_notes = None
                for call in deferred or ():
                    yield from self.footnote_call(call)
        elif isinstance(node, SoftBreak):
            yield f'<br{loc}>\n' if self.hard_line_breaks else '\n'
        elif isinstance(node, HardBreak):
            yield f'<br{loc}>\n'
        else:
            yield from super().inline(node)
