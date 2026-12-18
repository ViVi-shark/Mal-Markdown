"""Build the document outline after semantic block and inline parsing."""
from dataclasses import dataclass, field

from ..nodes import BlockNode, Heading, Section, SourceSpan


@dataclass(slots=True)
class _SectionFrame:
    heading: Heading
    contents: list[BlockNode] = field(default_factory=list)

    def finish(self) -> Section:
        span = self.heading.source
        if span is not None:
            end = max((child.source.end for child in self.contents
                       if child.source is not None), default=span.end)
            span = SourceSpan(span.start, max(span.end, end))
        return Section(level=self.heading.level, heading=self.heading.contents,
                       contents=tuple(self.contents), source=span, line=self.heading.line)


def group_sections(blocks: tuple[BlockNode, ...]) -> tuple[BlockNode, ...]:
    """Group only direct document headings, using a stack of increasing levels.

    Blocks before the first heading stay at the root. Skipped levels never
    synthesize sections. A same or higher-level heading closes open sections
    until its nearest preceding lower-numbered heading can be its parent.
    """
    root: list[BlockNode] = []
    stack: list[_SectionFrame] = []

    def close_section() -> None:
        section = stack.pop().finish()
        (stack[-1].contents if stack else root).append(section)

    for block in blocks:
        if isinstance(block, Heading):
            while stack and stack[-1].heading.level >= block.level:
                close_section()
            stack.append(_SectionFrame(block))
        else:
            (stack[-1].contents if stack else root).append(block)
    while stack:
        close_section()
    return tuple(root)
