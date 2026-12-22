"""Mutable inline sequence with stable token identities during reductions."""
from dataclasses import dataclass
from collections.abc import Iterator

from ....nodes import InlineNode, Text


@dataclass(slots=True)
class DelimiterRun:
    """A provisional run: materialize only when it survives a reduction."""
    marker: str
    remaining: int
    line: int | None = None


@dataclass(slots=True)
class PendingAttributes:
    raw: str
    properties: dict[str, str]
    start: int
    line: int | None = None


SequenceNode = InlineNode | DelimiterRun | PendingAttributes


@dataclass(slots=True, eq=False)
class Token:
    node: SequenceNode | None = None
    previous: 'Token | None' = None
    following: 'Token | None' = None


def coalesce(nodes: Iterator[InlineNode]) -> tuple[InlineNode, ...]:
    result: list[InlineNode] = []
    text: list[str] = []
    line: int | None = None
    for node in nodes:
        if isinstance(node, Text):
            if not text:
                line = node.line
            text.append(node.text)
        else:
            if text:
                result.append(Text(''.join(text), line=line))
                text.clear()
            result.append(node)
    if text:
        result.append(Text(''.join(text), line=line))
    return tuple(result)


class InlineSequence:
    """Sentinel-based linked sequence; wrapping preserves outside anchors."""

    def __init__(self) -> None:
        self.head = Token()
        self.tail = Token(previous=self.head)
        self.head.following = self.tail

    def insert_after(self, left: Token, node: SequenceNode) -> Token:
        right = left.following
        assert right is not None
        token = Token(node, left, right)
        left.following = right.previous = token
        return token

    def append(self, node: SequenceNode) -> Token:
        assert self.tail.previous is not None
        return self.insert_after(self.tail.previous, node)

    def remove(self, token: Token) -> None:
        left, right = token.previous, token.following
        assert left is not None and right is not None
        left.following, right.previous = right, left
        token.previous = token.following = None

    def take_between(self, left: Token, right: Token) -> tuple[InlineNode, ...]:
        """Remove and return the nodes strictly between two live anchors."""
        def collect() -> Iterator[InlineNode]:
            current = left.following
            while current is not right:
                assert current is not None and current.node is not None
                following = current.following
                node = current.node
                self.remove(current)
                if isinstance(node, DelimiterRun):
                    yield Text(node.marker * node.remaining, line=node.line)
                elif isinstance(node, PendingAttributes):
                    yield Text(node.raw, line=node.line)
                else:
                    yield node
                current = following
        contents = coalesce(collect())
        left.following, right.previous = right, left
        return contents

    def finish(self) -> tuple[InlineNode, ...]:
        return self.take_between(self.head, self.tail)

    def close(self) -> None:
        """Release all links, including sentinels, on success or failure."""
        current: Token | None = self.head
        while current is not None:
            following = current.following
            current.previous = current.following = None
            current = following
