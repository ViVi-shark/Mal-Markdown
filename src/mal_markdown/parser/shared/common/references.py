"""Document-scoped reference definitions and label normalization."""

import re
from collections.abc import Mapping
from types import MappingProxyType
from dataclasses import dataclass, field

from ....nodes.base import require_optional_string, require_string

_LABEL_SPACE = re.compile(r"[ \t\r\n]+")


def normalize_label(label: str) -> str:
    """Normalize a label's *raw interior*, excluding its outer brackets.

    Do not decode escapes or character references here. Syntax recognition
    (including length and valid brackets) belongs to the parser.
    """
    require_string(label, "label")
    return _LABEL_SPACE.sub(" ", label.casefold().strip(" \t\r\n"))


@dataclass(frozen=True, slots=True)
class ReferenceDefinition:
    destination: str
    title: str | None = None

    def __post_init__(self) -> None:
        require_string(self.destination, "destination")
        require_optional_string(self.title, "title")


@dataclass(slots=True)
class ReferenceMap:
    """Keep the first definition for each normalized label."""

    _definitions: dict[str, ReferenceDefinition] = field(
        default_factory=dict, init=False, repr=False,
    )

    def register(self, label: str, definition: ReferenceDefinition) -> bool:
        """Return True only if a new, nonempty normalized label is stored."""
        if not isinstance(definition, ReferenceDefinition):
            raise TypeError("definition must be a ReferenceDefinition")
        key = normalize_label(label)
        if not key or key in self._definitions:
            return False
        self._definitions[key] = definition
        return True

    def resolve(self, label: str) -> ReferenceDefinition | None:
        return self._definitions.get(normalize_label(label))

    def __len__(self) -> int:
        return len(self._definitions)

    def snapshot(self) -> Mapping[str, ReferenceDefinition]:
        """An independent, read-only view of the definitions at parse completion."""
        return MappingProxyType(dict(self._definitions))
