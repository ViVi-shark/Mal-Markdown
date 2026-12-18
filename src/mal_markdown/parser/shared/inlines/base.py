"""Structural contract for inline scanning rules."""

from typing import Protocol, TypeVar

from ...context import ParseContext

StateT = TypeVar("StateT", contravariant=True)


class InlineRule(Protocol[StateT]):
    """A rule consumes input or registers provisional tokens in parser state.

    True requires cursor advancement; False requires no state mutation.
    The dispatcher owns precedence, delimiter/bracket resolution and fallback.
    """

    def try_parse(self, state: StateT, context: ParseContext) -> bool: ...
