"""Per-inline mutable state; semantic nodes become immutable on reduction."""
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from ...context import ParseContext

from ..._syntax import Fragment
from ....nodes import InlineNode, Link, Text
from .bracket import BracketStack
from .delimiter import DelimiterStack
from .scanner import InlineScanner
from .sequence import InlineSequence, SequenceNode, Token


@dataclass(slots=True)
class InlineState:
    scanner: InlineScanner
    sequence: InlineSequence = field(default_factory=InlineSequence)
    delimiters: DelimiterStack = field(default_factory=DelimiterStack)
    brackets: BracketStack = field(default_factory=BracketStack)
    syntax: Fragment | None = None
    nested_parse: Callable[[str, ParseContext, int | None, Fragment | None],
                           tuple[InlineNode, ...]] | None = None
    allow_ruby: bool = True
    allow_inline_footnotes: bool = True
    nested_alt_size: int = field(default=0, init=False)
    _text: list[str] = field(default_factory=list, repr=False)
    _text_line: int | None = field(default=None, init=False, repr=False)

    def add_text(self, text: str, end: int) -> None:
        if not self._text:
            self._text_line = self.scanner.line
        self.scanner.advance_to(end)
        if text:
            self._text.append(text)

    def flush_text(self) -> None:
        if self._text:
            self.sequence.append(Text(''.join(self._text), line=self._text_line))
            self._text.clear()

    def emit(self, node: SequenceNode, end: int) -> Token:
        start = self.scanner.position
        line = self.scanner.line
        if line is not None:
            if isinstance(node, Link):
                # Autolinks synthesize the visible label from the matched token.
                labels = tuple(replace(label, line=line) for label in node.contents)
                node = replace(node, line=line, contents=labels)
            else:
                node = replace(node, line=line)
        self.scanner.advance_to(end)
        self.flush_text()
        if isinstance(node, Link):
            self.brackets.deactivate_links(start)
        return self.sequence.append(node)

    def finish(self) -> tuple[InlineNode, ...]:
        self.flush_text()
        self.delimiters.process(self.sequence, syntax=self.syntax)
        return self.sequence.finish()

    def close(self) -> None:
        self.delimiters.clear()
        self.brackets.clear()
        self.sequence.close()
        self._text.clear()
