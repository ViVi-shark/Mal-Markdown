"""Build the document outline after semantic block and inline parsing."""
from dataclasses import dataclass, field
import re

from ..shared.html_tags import CLOSE_TAG, OPEN_TAG
from ..nodes import BlockNode, Heading, HtmlBlock, Section, SourceSpan


# Ignore apparent tags in comments, quoted attributes and raw text.
_HTML_TOKEN = re.compile(rf'<!--.*?(?:-->|$)|{OPEN_TAG}|{CLOSE_TAG}', re.DOTALL)
_TAG_NAME = re.compile(r'<(/?)([A-Za-z][A-Za-z0-9-]*)')


@dataclass(slots=True)
class _SectionFrame:
    heading: Heading
    contents: list[BlockNode] = field(default_factory=list)

    def finish(self, end_offset: int | None = None) -> Section:
        span = self.heading.source
        if span is not None:
            end = max((child.source.end for child in self.contents
                       if child.source is not None), default=span.end)
            span = SourceSpan(span.start, max(span.end, end, end_offset or 0))
        return Section(level=self.heading.level, heading=self.heading.contents,
                       contents=tuple(self.contents), source=span, line=self.heading.line,
                       heading_attributes=self.heading.attributes)


def group_sections(blocks: tuple[BlockNode, ...], *,
                   section_ends: set[int] | None = None) -> tuple[BlockNode, ...]:
    """Group only direct document headings, using a stack of increasing levels.

    Blocks before the first heading stay at the root. Skipped levels never
    synthesize sections. A same or higher-level heading closes open sections
    until its nearest preceding lower-numbered heading can be its parent.
    """
    root: list[BlockNode] = []
    stack: list[_SectionFrame] = []

    def close_section(end_offset: int | None = None) -> None:
        section = stack.pop().finish(end_offset)
        (stack[-1].contents if stack else root).append(section)

    openings: dict[str, list[int]] = {}
    for block in blocks:
        if section_ends is not None and isinstance(block, HtmlBlock) and block.source:
            # A raw closing HTML tag can end a section whose opening tag
            # precedes the section heading, without inserting a fake heading.
            tail = len(block.text.rstrip())
            raw = ''
            for match in _HTML_TOKEN.finditer(block.text):
                tag = _TAG_NAME.match(match[0])
                if not tag:
                    continue
                name = tag[2].lower()
                if raw:
                    if tag[1] and name == raw:
                        raw = ''
                    continue
                if not tag[1]:
                    if name in ('script', 'style', 'textarea', 'title'):
                        raw = name
                    elif not match[0].endswith('/>'):
                        openings.setdefault(name, []).append(block.source.start)
                elif openings.get(name):
                    begin = openings[name].pop()
                    if match.end() == tail:
                        while stack and stack[-1].heading.source and (
                                stack[-1].heading.source.start > begin):
                            close_section()
        if isinstance(block, Heading):
            end = (section_ends is not None and block.source is not None
                   and block.source.start in section_ends)
            matched = end and any(frame.heading.level == block.level for frame in stack)
            while stack and stack[-1].heading.level >= block.level:
                close_section(block.source.end if matched and block.source
                              and stack[-1].heading.level == block.level else None)
            if matched:
                continue
            if block.standalone:
                (stack[-1].contents if stack else root).append(block)
            else:
                stack.append(_SectionFrame(block))
        else:
            (stack[-1].contents if stack else root).append(block)
    while stack:
        close_section()
    return tuple(root)
