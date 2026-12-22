"""Shared phase 2 dispatcher and specification-specific inline rules."""
from .vfm_math import VfmMathRule
from .vfm_footnotes import VfmFootnoteReferenceRule, VfmInlineFootnoteRule
from ...gfm_on_github.emoji import EmojiRule
from ...gfm_on_github.inlines import FootnoteRule, InlineMathRule
from ...spec import MarkdownSpec, features_for, normalize_spec
from ..._syntax import Fragment, FragmentKey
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
from .vfm import AttributeRule, RubyRule


class InlineParser:
    """Stateless parser for the contents of one paragraph or heading.

    Standalone inline input is numbered relative to the supplied fragment.
    """

    def __init__(self, *, spec: str | None = None, line_numbers: bool | None = None) -> None:
        self.line_numbers = None if line_numbers is None else check_line_numbers(line_numbers)
        self.spec = None if spec is None else normalize_spec(spec)
        self._rules = self._rules_for(MarkdownSpec.COMMONMARK)
        self._profile_rules: dict[str, tuple[InlineRule[InlineState], ...]] = {
            mode: self._rules_for(mode) for mode in MarkdownSpec
            if mode != MarkdownSpec.COMMONMARK
        }

    @staticmethod
    def _rules_for(spec: str) -> tuple[InlineRule[InlineState], ...]:
        features = features_for(spec)
        rules: list[InlineRule[InlineState]] = []
        stops = ''
        if features.github_math:
            rules.append(InlineMathRule())
            stops += '$'
        if features.vfm_math:
            rules.append(VfmMathRule())
            stops += '$'
        if features.github_footnotes:
            rules.append(FootnoteRule())
        if features.vfm_footnotes:
            rules.extend((VfmFootnoteReferenceRule(), VfmInlineFootnoteRule()))
            stops += '^'
        if features.github_emoji:
            rules.append(EmojiRule())
            stops += ':'
        if features.extended_autolinks:
            rules.append(ExtendedAutolinkRule())
        if features.strikethrough:
            rules.append(StrikethroughRule())
        rules.extend((
            LineBreakRule(), EscapeRule(), EntityRule(), CodeSpanRule(),
            AutolinkRule(), HtmlInlineRule(), EmphasisRule(), BracketRule(),
        ))
        if features.vfm_rules:
            rules.extend((AttributeRule(), RubyRule()))
            stops += '{'
        if features.extended_autolinks or features.strikethrough or stops:
            rules.append(TextRule(plain_pattern(stops)))
        else:
            rules.append(TextRule())
        return tuple(rules)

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
                        key: FragmentKey | None, *, preserve_trailing: bool = False
                        ) -> tuple[InlineNode, ...]:
        """Block inputs have already been trimmed and mapped by their producing rule."""
        require_string(source, "inline source")
        # BlockParser already normalizes these; support direct API calls too.
        source = source.replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '\ufffd')
        if line is not None:
            line += source.count('\n', 0, len(source) - len(source.lstrip(' \t\n')))
        syntax = None
        if context._syntax is not None and key is not None:
            fragments = context._syntax.fragments
            if context._syntax.window is None:
                syntax = fragments.pop(key)
            else:
                syntax = fragments.pop(key, None)
        prepared = source.lstrip(' \t\n') if preserve_trailing else source.strip(' \t\n')
        return self._scan(prepared, context, line, syntax,
                          allow_ruby=not isinstance(key, tuple))

    def _scan(self, source: str, context: ParseContext, line: int | None,
              syntax: Fragment | None, *, allow_ruby: bool = True,
              depth: int = 0) -> tuple[InlineNode, ...]:
        state = InlineState(InlineScanner(source, line=line), syntax=syntax,
                            allow_ruby=allow_ruby, allow_inline_footnotes=depth < 32)
        if context.spec == MarkdownSpec.VFM:
            def nested_parse(raw: str, ctx: ParseContext, ln: int | None,
                             fragment: Fragment | None) -> tuple[InlineNode, ...]:
                return self._scan(raw, ctx, ln, fragment, allow_ruby=allow_ruby,
                                  depth=depth + 1)
            state.nested_parse = nested_parse
        rules = self._profile_rules.get(context.spec, self._rules)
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
