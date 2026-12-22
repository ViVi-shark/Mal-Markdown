"""Delimiter stack and CommonMark emphasis reduction (original run lengths)."""
from dataclasses import dataclass

from ..._syntax import Fragment
from ....nodes import Emphasis, StrongEmphasis, Strikethrough
from .sequence import DelimiterRun, InlineSequence, PendingAttributes, Token


@dataclass(slots=True, eq=False)
class Delimiter:
    token: Token
    position: int  # first unconsumed character, independent of the original length
    marker: str
    length: int
    can_open: bool
    can_close: bool
    remaining: int
    previous: 'Delimiter | None' = None
    following: 'Delimiter | None' = None

    def matches(self, closer: 'Delimiter') -> bool:
        if not self.can_open or self.marker != closer.marker:
            return False
        if self.marker == '~':
            return self.length == closer.length
        # Rule of three uses original lengths, even after partial consumption.
        return (not (self.can_close or closer.can_open)
                or (self.length + closer.length) % 3 != 0
                or (self.length % 3 == 0 and closer.length % 3 == 0))


class DelimiterStack:
    def __init__(self) -> None:
        self.first: Delimiter | None = None
        self.last: Delimiter | None = None

    def push(self, delimiter: Delimiter) -> None:
        delimiter.previous = self.last
        if self.last is None:
            self.first = delimiter
        else:
            self.last.following = delimiter
        self.last = delimiter

    def remove(self, delimiter: Delimiter) -> None:
        left, right = delimiter.previous, delimiter.following
        if left is None:
            self.first = right
        else:
            left.following = right
        if right is None:
            self.last = left
        else:
            right.previous = left
        delimiter.previous = delimiter.following = None

    def clear(self) -> None:
        while self.last is not None:
            self.remove(self.last)

    def _consume(self, delimiter: Delimiter, count: int, sequence: InlineSequence) -> None:
        delimiter.remaining -= count
        if delimiter.remaining:
            run = delimiter.token.node
            assert isinstance(run, DelimiterRun)
            run.remaining = delimiter.remaining
        else:
            sequence.remove(delimiter.token)
            self.remove(delimiter)

    def _first_after(self, bottom: int) -> Delimiter | None:
        """Find the first candidate above the current reduction boundary."""
        current = self.last
        while current is not None and current.position > bottom:
            if current.previous is None or current.previous.position <= bottom:
                break
            current = current.previous
        return current

    def _wrap(
        self, opener: Delimiter, closer: Delimiter, sequence: InlineSequence,
        syntax: Fragment | None,
    ) -> Delimiter | None:
        """Reduce a matched pair and return the next closer candidate."""
        count = 2 if min(opener.remaining, closer.remaining) >= 2 else 1
        node_type = (Strikethrough if opener.marker == '~'
                     else StrongEmphasis if count == 2 else Emphasis)
        if syntax is not None:
            # Openers lose characters from the right, closers from the left.
            left = opener.position + opener.remaining
            right = closer.position
            kind = 'strong' if node_type is StrongEmphasis else node_type.type
            syntax.record(kind, left - count, left, 'marker')
            syntax.record(kind, left, right)
            syntax.record(kind, right, right + count, 'marker')
        children = sequence.take_between(opener.token, closer.token)
        assert isinstance(opener.token.node, DelimiterRun)
        properties: dict[str, str] = {}
        pending = closer.token.following
        if (closer.remaining == count and pending is not None
                and isinstance(pending.node, PendingAttributes)):
            attr = pending.node
            properties = attr.properties
            if syntax is not None:
                syntax.record('attribute', attr.start, attr.start + len(attr.raw), 'marker')
            sequence.remove(pending)
        sequence.insert_after(opener.token, node_type(children, line=opener.token.node.line,
                                                     attributes=properties))
        while opener.following is not closer:
            assert opener.following is not None
            self.remove(opener.following)
        following = closer.following
        self._consume(opener, count, sequence)
        self._consume(closer, count, sequence)
        if closer.remaining:
            # A run may close one node and open the next, as in **a***b*.
            closer.position += count
        return following

    def process(self, sequence: InlineSequence, *, bottom: int = -1,
                syntax: Fragment | None = None) -> None:
        """Resolve only runs after bottom; leave outer runs available for later.

        Failed searches advance a lower bound by marker, closer flanking and
        original length modulo three, avoiding repeated scans of failed openers.
        """
        current = self._first_after(bottom)
        floors: dict[tuple[str, bool, int], int] = {}
        while current is not None and current.position > bottom:
            if not current.can_close:
                current = current.following
                continue
            key = (current.marker, current.can_open, current.length % 3)
            floor = floors.get(key, bottom)
            opener = current.previous
            while opener is not None and opener.position > floor:
                if opener.matches(current):
                    break
                opener = opener.previous
            else:
                floors[key] = max(floor, current.previous.position if current.previous else bottom)
                following = current.following
                if not current.can_open:
                    self.remove(current)
                current = following
                continue
            assert opener is not None
            following = self._wrap(opener, current, sequence, syntax)
            if current.remaining == 0:
                current = following
        while self.last is not None and self.last.position > bottom:
            self.remove(self.last)
