"""Exercise the contracts with test doubles, not Markdown rules."""

import unittest
from dataclasses import dataclass

from mal_markdown.parser.blocks.base import BlockRule, Continuation
from mal_markdown.parser.context import ParseContext
from mal_markdown.parser.inlines.base import InlineRule


@dataclass
class DummyState:
    position: int = 0


class DummyInlineRule:
    def try_parse(self, state: DummyState, context: ParseContext) -> bool:
        if state.position:
            return False
        state.position += 1
        return True


class DummyBlockRule:
    def try_start(self, state: DummyState, context: ParseContext) -> bool:
        state.position += 1
        return True

    def try_continue(self, state: DummyState, frame: str, context: ParseContext) -> Continuation:
        return Continuation.NO_MATCH

    def finalize(self, state: DummyState, frame: str, context: ParseContext) -> None:
        pass


class ContractTests(unittest.TestCase):
    def test_inline_rule_contract(self):
        rule: InlineRule[DummyState] = DummyInlineRule()
        state, context = DummyState(), ParseContext()
        self.assertTrue(rule.try_parse(state, context))
        self.assertFalse(rule.try_parse(state, context))
        self.assertEqual(state.position, 1)

    def test_block_rule_contract(self):
        rule: BlockRule[DummyState, str] = DummyBlockRule()
        state, context = DummyState(), ParseContext()
        self.assertTrue(rule.try_start(state, context))
        self.assertEqual(rule.try_continue(state, "frame", context), Continuation.NO_MATCH)
        rule.finalize(state, "frame", context)
        self.assertEqual(state.position, 1)
