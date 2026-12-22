"""Unmatched link/image openings, with constant-time link deactivation."""
from dataclasses import dataclass, field

from .sequence import Token


@dataclass(slots=True)
class Bracket:
    token: Token
    position: int
    label_start: int
    image: bool


@dataclass(slots=True)
class BracketStack:
    _openings: list[Bracket] = field(default_factory=list)
    _last_link: int = -1
    image_depth: int = field(default=0, init=False)

    def push(self, bracket: Bracket) -> None:
        self._openings.append(bracket)
        self.image_depth += int(bracket.image)

    def clear(self) -> None:
        self._openings.clear()
        self.image_depth = 0

    def peek(self) -> Bracket | None:
        return self._openings[-1] if self._openings else None

    def pop(self) -> Bracket:
        bracket = self._openings.pop()
        self.image_depth -= int(bracket.image)
        return bracket

    def active(self, bracket: Bracket) -> bool:
        return bracket.image or bracket.position > self._last_link

    def deactivate_links(self, position: int) -> None:
        self._last_link = position
