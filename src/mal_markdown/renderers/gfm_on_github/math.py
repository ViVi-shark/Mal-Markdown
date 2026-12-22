"""Injectable conversion of opaque formula text into trusted HTML."""
from typing import Protocol

from ..commonmark.text import escaped


class MathRenderer(Protocol):
    def __call__(self, text: str, /, *, display: bool, line: int | None) -> str:
        """Return trusted HTML for unescaped formula text.

        VFM double-dollar formulas request display style but are inline AST
        nodes; return phrasing-compatible markup for that input profile.
        """
        ...


def code_math(text: str, /, *, display: bool, line: int | None) -> str:
    """Display source literally until the caller supplies a typesetter."""
    attr = '' if line is None else f' data-source-line="{line}"'
    code = f'<code{attr}>{escaped(text)}</code>'
    return f'<pre{attr}>{code}</pre>' if display else code
