"""Structural contracts for block rules, not a parser implementation."""

from enum import Enum, auto
from typing import Protocol, TypeVar

from ...context import ParseContext

StateT = TypeVar("StateT", contravariant=True)
FrameT = TypeVar("FrameT", contravariant=True)


class Continuation(Enum):
    NO_MATCH = auto()
    CONTINUE = auto()
    CLOSE_CONSUMED = auto()


class BlockRule(Protocol[StateT, FrameT]):
    """Rules operate on parser-owned mutable state and open block frames.

    A failed start or continuation must leave state unchanged. A successful
    start must advance the cursor, consume a line, or open a new frame.
    The dispatcher owns precedence, lazy continuation and frame ordering.
    """

    def try_start(self, state: StateT, context: ParseContext) -> bool: ...

    def try_continue(
        self, state: StateT, frame: FrameT, context: ParseContext,
    ) -> Continuation: ...

    def finalize(self, state: StateT, frame: FrameT, context: ParseContext) -> None: ...
