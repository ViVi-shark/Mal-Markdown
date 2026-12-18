"""Test-only projection from semantic AST to official HTML expectations.

Not part of the distribution. All semantic inline nodes are supported.
The original expected HTML is used unchanged. No external parser is involved.
"""
from html import escape
from mal_markdown.parser.gfm.html import filter_html
from urllib.parse import quote

from mal_markdown.nodes import (BlockQuote, CodeBlock, CodeSpan, Document, HardBreak,
                                Heading, HtmlBlock, HtmlInline, Link, ListBlock, Emphasis, StrongEmphasis, Image,
                                Paragraph, Section, SoftBreak, Text, ThematicBreak, Strikethrough, Table)


def escaped(text: str) -> str:
    return escape(text, quote=False).replace('"', '&quot;')


def plain_text(nodes) -> str:
    result = []
    for node in nodes:
        if isinstance(node, (Text, CodeSpan)):
            result.append(node.text)
        elif isinstance(node, (SoftBreak, HardBreak)):
            result.append('\n')
        elif isinstance(node, (Emphasis, StrongEmphasis, Strikethrough, Link, Image)):
            result.append(plain_text(node.contents))
        # Raw HTML is not rendered in image alt text.
    return ''.join(result)


def inline_html(nodes) -> str:
    result = []
    for node in nodes:
        if isinstance(node, Text):
            result.append(escaped(node.text))
        elif isinstance(node, CodeSpan):
            result.append('<code>' + escaped(node.text) + '</code>')
        elif isinstance(node, HtmlInline):
            result.append(filter_html(node.text) if node.tagfilter else node.text)
        elif isinstance(node, HardBreak):
            result.append('<br />\n')
        elif isinstance(node, SoftBreak):
            result.append('\n')
        elif isinstance(node, Strikethrough):
            result.append('<del>' + inline_html(node.contents) + '</del>')
        elif isinstance(node, (Emphasis, StrongEmphasis)):
            tag = 'em' if isinstance(node, Emphasis) else 'strong'
            result.append(f'<{tag}>' + inline_html(node.contents) + f'</{tag}>')
        elif isinstance(node, Image):
            destination = quote(node.destination, safe=";/?:@&=+$,-_.!~*'()#%")
            title = '' if node.title is None else f' title="{escaped(node.title)}"'
            result.append(f'<img src="{escaped(destination)}" alt="{escaped(plain_text(node.contents))}"{title} />')
        elif isinstance(node, Link):
            destination = quote(node.destination, safe=";/?:@&=+$,-_.!~*'()#%")
            title = '' if node.title is None else f' title="{escaped(node.title)}"'
            result.append(f'<a href="{escaped(destination)}"{title}>'
                          + inline_html(node.contents) + '</a>')
        else:
            raise AssertionError(f'unsupported node: {node!r}')
    return ''.join(result)


def table_html(table):
    result = ['<table>\n<thead>\n']
    for index, row in enumerate(table.contents):
        if index == 1:
            result.append('<tbody>\n')
        result.append('<tr>\n')
        tag = 'td' if index else 'th'
        for alignment, cell in zip(table.alignments, row.contents):
            attr = '' if alignment == 'none' else f' align="{alignment}"'
            result.append(f'<{tag}{attr}>' + inline_html(cell.contents) + f'</{tag}>\n')
        result.append('</tr>\n')
        if index == 0:
            result.append('</thead>\n')
    if len(table.contents) > 1:
        result.append('</tbody>\n')
    return ''.join(result) + '</table>\n'


def block_html(block) -> str:
    if isinstance(block, Table):
        return table_html(block)
    # Section is semantic grouping, not part of CommonMark's expected HTML.
    if isinstance(block, Section):
        return (f'<h{block.level}>' + inline_html(block.heading) + f'</h{block.level}>\n'
                + ''.join(map(block_html, block.contents)))
    if isinstance(block, Paragraph):
        return '<p>' + inline_html(block.contents) + '</p>\n'
    if isinstance(block, Heading):
        return f'<h{block.level}>' + inline_html(block.contents) + f'</h{block.level}>\n'
    if isinstance(block, ThematicBreak):
        return '<hr />\n'
    if isinstance(block, CodeBlock):
        info = block.info.split(None, 1)[0] if block.info and block.info.split() else ''
        attr = f' class="language-{escaped(info)}"' if info else ''
        return f'<pre><code{attr}>' + escaped(block.text) + '</code></pre>\n'
    if isinstance(block, HtmlBlock):
        raw = filter_html(block.text) if block.tagfilter else block.text
        return raw if raw.endswith('\n') else raw + '\n'
    if isinstance(block, BlockQuote):
        return '<blockquote>\n' + ''.join(map(block_html, block.contents)) + '</blockquote>\n'
    if isinstance(block, ListBlock):
        tag = 'ol' if block.ordered else 'ul'
        attr = f' start="{block.start}"' if block.ordered and block.start != 1 else ''
        result = [f'<{tag}{attr}>\n']
        for item in block.contents:
            result.append('<li>')
            if item.contents and not (block.tight and isinstance(item.contents[0], Paragraph)):
                result.append('\n')
            for index, child in enumerate(item.contents):
                checkbox = ''
                if index == 0 and item.checked is not None:
                    checked = ' checked=""' if item.checked else ''
                    checkbox = f'<input{checked} disabled="" type="checkbox"> '
                if checkbox and not block.tight:
                    result.append('<p>' + checkbox + inline_html(child.contents) + '</p>\n')
                elif block.tight and isinstance(child, Paragraph):
                    result.append(checkbox)
                    result.append(inline_html(child.contents))
                    if index + 1 < len(item.contents):
                        result.append('\n')
                else:
                    result.append(block_html(child))
            result.append('</li>\n')
        result.append(f'</{tag}>\n')
        return ''.join(result)
    raise AssertionError(f'unsupported block: {block!r}')


def project_html(document: Document) -> str:
    return ''.join(map(block_html, document.contents))
