"""HTML text, double-quoted attributes and accessible plain-text equivalents."""
from collections.abc import Callable
from html import escape
import re
from urllib.parse import quote

from ...nodes import (
    CodeSpan, Document, Emphasis, HardBreak, Heading, Image, InlineNode, Link,
    Section, SoftBreak, StrongEmphasis, Text,
)


def escaped(value: str) -> str:
    return escape(value, quote=False).replace('"', '&quot;')


def url(value: str, *, allow_unsafe: bool = False) -> str:
    """Escape the URL separately from the attribute that contains it."""
    scheme, separator, _ = value.partition(':')
    if separator and not allow_unsafe:
        scheme = re.sub(r'[\x00-\x20]', '', scheme).lower()
        if scheme in ('javascript', 'vbscript', 'data', 'file'):
            return ''
    return escaped(quote(value, safe=";/?:@&=+$,-_.!~*'()#%"))


PlainExtension = Callable[[InlineNode], str | tuple[InlineNode, ...]]


def plain(nodes: tuple[InlineNode, ...], extension: PlainExtension) -> str:
    """Flatten image descriptions and document titles without emitting markup."""
    parts: list[str] = []
    stack = list(reversed(nodes))
    while stack:
        node = stack.pop()
        if isinstance(node, (Text, CodeSpan)):
            parts.append(node.text)
        elif isinstance(node, (HardBreak, SoftBreak)):
            parts.append('\n')
        elif isinstance(node, (Link, Image, Emphasis, StrongEmphasis)):
            stack.extend(reversed(node.contents))
        else:
            value = extension(node)
            if isinstance(value, str):
                parts.append(value)
            else:
                stack.extend(reversed(value))
    return ''.join(parts)


def document_title(document: Document, extension: PlainExtension) -> str | None:
    """Only a unique level-one heading in the document outline can supply a title."""
    candidates = (block for block in document.contents
                  if isinstance(block, (Heading, Section)) and block.level == 1)
    heading = next(candidates, None)
    if heading is None or next(candidates, None) is not None:
        return None
    nodes = heading.heading if isinstance(heading, Section) else heading.contents
    return ' '.join(plain(nodes, extension).split()) or None
