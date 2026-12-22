"""Document-local VFM heading identifiers."""
import re
from bisect import bisect_right

from ._slug_chars import BOUNDS

from ...nodes import (
    CodeSpan, Heading, HtmlInline, Image, InlineFootnote, InlineNode, Ruby, Strikethrough, Text,
)


def heading_text(nodes: tuple[InlineNode, ...]) -> str:
    parts: list[str] = []
    stack = list(reversed(nodes))
    while stack:
        node = stack.pop()
        if isinstance(node, (Text, CodeSpan, HtmlInline)):
            parts.append(node.text)
        elif isinstance(node, Image):
            if node.alt_text is None:
                stack.extend(reversed(node.contents))
            else:
                parts.append(node.alt_text)
        elif isinstance(node, InlineFootnote):
            continue
        elif isinstance(node, Ruby):
            stack.extend(reversed(node.contents))
        elif isinstance(node, Strikethrough) or hasattr(node, 'contents'):
            stack.extend(reversed(getattr(node, 'contents')))
    return re.sub(r'<[^<>]*>', '', ''.join(parts))


class Slugger:
    def __init__(self) -> None:
        self.occurrences: dict[str, int] = {}

    def slug(self, heading: Heading) -> str:
        explicit = heading.attributes.get('id')
        text = explicit or heading_text(heading.contents).lower()
        base = ''.join(c for c in text if bisect_right(BOUNDS, ord(c)) % 2).replace(' ', '-')
        result = base
        while result in self.occurrences:
            self.occurrences[base] += 1
            result = f'{base}-{self.occurrences[base]}'
        self.occurrences[result] = 0
        return result
