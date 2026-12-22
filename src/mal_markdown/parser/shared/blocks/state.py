"""Mutable per-parse state for the block rule dispatcher."""

from dataclasses import dataclass, field
from typing import Callable

from ...context import ParseContext
from ....nodes import SourceSpan
from ...source import LineScanner
from .base import BlockRule, Continuation
from .model import RawBlock, LeafBlock
from .containers import ContainerFrame


@dataclass(slots=True)
class Frame:
    start: int
    end: int
    lines: list[str] = field(default_factory=list)
    line_starts: list[int] = field(default_factory=list)
    vfm_math_seen: bool = field(default=False, kw_only=True)

    @property
    def span(self) -> SourceSpan:
        return SourceSpan(self.start, self.end)


@dataclass(slots=True)
class BlockState:
    """Leaf state bound to the innermost container; the session owns lines."""

    blocks: list[RawBlock] = field(default_factory=list)
    frame: Frame | None = None
    rule: BlockRule['BlockState', Frame] | None = None
    scanner: LineScanner | None = None
    task_item: ContainerFrame | None = None
    on_start: Callable[[], None] = field(default=lambda: None)

    @property
    def line(self) -> LineScanner:
        assert self.scanner is not None
        return self.scanner

    def advance(self) -> None:
        """Mark the current physical line consumed; the session loads the next."""
        self.scanner = None

    def consume(self, text: str | None = None) -> None:
        assert self.frame is not None
        if text is not None:
            self.frame.lines.append(text)
            self.frame.line_starts.append(self.line.line.start)
        self.frame.end = self.line.line.end
        self.advance()

    def continue_open(self, context: ParseContext) -> Continuation:
        """Continue the paired open rule and frame, if any."""
        rule, frame = self.rule, self.frame
        if rule is None or frame is None:
            raise AssertionError('no open leaf to continue')
        return rule.try_continue(self, frame, context)

    def close(self, context: ParseContext) -> None:
        if self.frame is not None:
            assert self.rule is not None
            self.rule.finalize(self, self.frame, context)
            self.frame = None
            self.rule = None

    def begin(
        self, rule: BlockRule['BlockState', Frame], frame: Frame,
        context: ParseContext,
    ) -> None:
        self.close(context)
        self.on_start()
        self.rule, self.frame = rule, frame

    def emit(self, block: LeafBlock, context: ParseContext) -> None:
        self.close(context)
        self.on_start()
        self.blocks.append(block)
        self.advance()

    def new_frame(self) -> Frame:
        return Frame(self.line.line.start, self.line.line.start)

    @property
    def line_span(self) -> SourceSpan:
        return SourceSpan(self.line.line.start, self.line.line.end)
