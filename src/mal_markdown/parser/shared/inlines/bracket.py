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

    def push(self, bracket: Bracket) -> None:
        self._openings.append(bracket)

    def clear(self) -> None:
        self._openings.clear()

    def peek(self) -> Bracket | None:
        return self._openings[-1] if self._openings else None

    def pop(self) -> Bracket:
        return self._openings.pop()

    def active(self, bracket: Bracket) -> bool:
        return bracket.image or bracket.position > self._last_link

    def deactivate_links(self, position: int) -> None:
        self._last_link = position
