"""Shared phase 2 dispatcher and specification-specific inline rules."""
from ...gfm_on_github.emoji import EmojiRule
from ...gfm_on_github.inlines import FootnoteRule, InlineMathRule
from ...spec import MarkdownSpec, uses_gfm, normalize_spec
from ..._syntax import FragmentKey
from ...context import ParseContext, check_line_numbers, resolve_context
from ....nodes.base import require_string
from ....nodes import InlineNode
from ...gfm.autolinks import ExtendedAutolinkRule, plain_pattern
from ...gfm.strikethrough import StrikethroughRule
from .autolink import AutolinkRule
from .base import InlineRule
from .bracket_rule import BracketRule
from .emphasis import EmphasisRule
from .code_span import CodeSpanRule
from .html_inline import HtmlInlineRule
from .line_break import LineBreakRule
from .scanner import InlineScanner
from .state import InlineState
from .text import EntityRule, EscapeRule, TextRule


class InlineParser:
    """Stateless parser for the contents of one paragraph or heading.

    Standalone inline input is numbered relative to the supplied fragment.
    """

    def __init__(self, *, spec: str | None = None, line_numbers: bool | None = None) -> None:
        self.line_numbers = None if line_numbers is None else check_line_numbers(line_numbers)
        self.spec = None if spec is None else normalize_spec(spec)
        self._rules: tuple[InlineRule[InlineState], ...] = (
            LineBreakRule(), EscapeRule(), EntityRule(), CodeSpanRule(),
            AutolinkRule(), HtmlInlineRule(), EmphasisRule(), BracketRule(), TextRule(),
        )

        self._gfm_rules: tuple[InlineRule[InlineState], ...] = (
            ExtendedAutolinkRule(), StrikethroughRule(), *self._rules[:-1],
            TextRule(plain_pattern()),
        )

        self._github_rules: tuple[InlineRule[InlineState], ...] = (
            InlineMathRule(), FootnoteRule(), EmojiRule(),
            *self._gfm_rules[:-1], TextRule(plain_pattern('$:')),
        )

    def parse(
        self, source: str, *, context: ParseContext | None = None, spec: str | None = None,
        line_numbers: bool | None = None,
    ) -> tuple[InlineNode, ...]:
        """Normalize inline text and resolve references using the given context.

        A missing context creates an isolated reference table.
        """
        context = resolve_context(context, self.spec if spec is None else spec,
                                  self.line_numbers if line_numbers is None else line_numbers)
        return self.parse_at(source, context, 1 if context.line_numbers else None)

    def parse_at(self, source: str, context: ParseContext,
                 line: int | None) -> tuple[InlineNode, ...]:
        """Parse a fragment whose first physical line is already known."""
        return self._parse_fragment(source, context, line, None)

    def _parse_fragment(self, source: str, context: ParseContext, line: int | None,
                        key: FragmentKey | None) -> tuple[InlineNode, ...]:
        """Block inputs have already been trimmed and mapped by their producing rule."""
        require_string(source, "inline source")
        # BlockParser already normalizes these; support direct API calls too.
        source = source.replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '\ufffd')
        if line is not None:
            line += source.count('\n', 0, len(source) - len(source.lstrip(' \t\n')))
        state = InlineState(InlineScanner(source.strip(' \t\n'), line=line))
        if context._syntax is not None and key is not None:
            fragments = context._syntax.fragments
            if context._syntax.window is None:
                state.syntax = fragments.pop(key)
            else:
                state.syntax = fragments.pop(key, None)
        rules = self._gfm_rules if uses_gfm(context.spec) else self._rules
        if context.spec == MarkdownSpec.GFM_ON_GITHUB:
            rules = self._github_rules
        try:
            while not state.scanner.done:
                for rule in rules:
                    if rule.try_parse(state, context):
                        break
                else:
                    raise AssertionError('no inline rule consumed input')
            result = state.finish()
            if state.syntax is not None:
                state.syntax.finish()
            return result
        finally:
            state.close()


def parse_inlines(
    source: str, *, context: ParseContext | None = None, spec: str | None = None,
    line_numbers: bool | None = None,
) -> tuple[InlineNode, ...]:
    """Parse one block's inline content into immutable semantic nodes."""
    return InlineParser().parse(source, context=context, spec=spec, line_numbers=line_numbers)
