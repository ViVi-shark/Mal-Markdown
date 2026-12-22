"""State shared by the two parsing phases of a single document."""
from bisect import bisect_right
from dataclasses import dataclass, field
import re

from ..nodes import LinkDefinition
from ._syntax import SyntaxRecorder
from .spec import MarkdownSpec, normalize_spec
from .shared.common.references import ReferenceMap


def check_line_numbers(value: bool) -> bool:
    if type(value) is not bool:
        raise TypeError('line_numbers must be a boolean')
    return value


@dataclass(slots=True)
class ParseContext:
    """Create a fresh context for every parse, including parser reuse."""

    references: ReferenceMap = field(default_factory=ReferenceMap)
    spec: str = field(default=MarkdownSpec.COMMONMARK, kw_only=True)
    line_numbers: bool = field(default=False, kw_only=True)
    vfm_math: bool = field(default=True, kw_only=True)
    _vfm_math_enabled: bool = field(default=True, init=False, repr=False)
    footnotes: dict[str, str] = field(default_factory=dict, init=False, repr=False)
    link_definitions: list[LinkDefinition] = field(default_factory=list, init=False, repr=False)
    _syntax: SyntaxRecorder | None = field(default=None, init=False, repr=False, compare=False)
    _starts: list[int] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self.spec = normalize_spec(self.spec)
        check_line_numbers(self.line_numbers)
        if type(self.vfm_math) is not bool:
            raise TypeError("vfm_math must be a boolean")
        if not self.vfm_math and self.spec != MarkdownSpec.VFM:
            raise ValueError("vfm_math=False requires the VFM input specification")
        self._vfm_math_enabled = self.vfm_math

    def index_source(self, normalized: str) -> None:
        if self.line_numbers:
            self._starts = [m.end() for m in re.finditer('\n', normalized)]

    def line_at(self, offset: int) -> int | None:
        return 1 + bisect_right(self._starts, offset) if self.line_numbers else None


def resolve_context(
    context: ParseContext | None, spec: str | None = None, line_numbers: bool | None = None,
) -> ParseContext:
    """Honor an existing document context and reject mixed options."""
    if line_numbers is not None:
        check_line_numbers(line_numbers)
    if context is None:
        return ParseContext(spec=MarkdownSpec.COMMONMARK if spec is None else spec,
                            line_numbers=False if line_numbers is None else line_numbers)
    if not isinstance(context, ParseContext):
        raise TypeError("context must be a ParseContext or None")
    if spec is not None and normalize_spec(spec) != context.spec:
        raise ValueError("spec conflicts with the supplied ParseContext")
    if line_numbers is not None and line_numbers != context.line_numbers:
        raise ValueError("line_numbers conflicts with the supplied ParseContext")
    return context
