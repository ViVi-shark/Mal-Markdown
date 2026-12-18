"""Regression contracts for stage 7 performance and allocation fixes.

No wall-clock assertions: timing and memory comparisons live in audits/.
"""
import random
import unittest
from unittest.mock import patch

from mal_markdown import parse_ast, parse_inlines
from mal_markdown.parser.blocks.parser import _BlockSession
from mal_markdown.parser.blocks.thematic_break import is_thematic_break
from mal_markdown.parser.common.link_syntax import DestinationIndex
from mal_markdown.parser.context import ParseContext
from mal_markdown.parser.inlines.parser import InlineParser
from mal_markdown.parser.inlines.state import InlineState
from mal_markdown.nodes import Text
from mal_markdown.parser.source import LineScanner, SourceLine


class LineViewTests(unittest.TestCase):
    def test_views_share_physical_buffer_and_preserve_partial_tabs(self):
        source = SourceLine(' \t>\t-\t  x', 20, 31, 2, True)
        first = LineScanner(source).after_columns(2)
        self.assertEqual(first.text, '  >\t-\t  x')
        second = LineScanner(first).after_prefix(1)
        self.assertEqual(second.text, '\t-\t  x')
        self.assertEqual(second.column, 5)
        third = LineScanner(second).after_columns(1)
        self.assertEqual(third.text, '  -\t  x')
        self.assertEqual(third.column, 6)
        self.assertIs(third._buffer, source._buffer)
        self.assertEqual((third.start, third.end, third.number, third.has_ending),
                         (20, 31, 2, True))

    def test_thematic_suffix_matches_original_predicate(self):
        rng = random.Random(701)
        for _ in range(1000):
            text = ''.join(rng.choices(' *-_\tx', k=rng.randrange(60)))
            physical = SourceLine(text, 0, len(text), 1, False)
            for offset in range(len(text) + 1):
                view = physical._view(offset, 0, offset)
                line = LineScanner(view)
                markers = line.content.replace(' ', '').replace('\t', '')
                expected = (line.indent < 4 and len(markers) >= 3
                            and markers[0] in '*-_'
                            and all(c == markers[0] for c in markers))
                self.assertEqual(is_thematic_break(line), expected, (text, offset))

    def test_deep_list_and_horizontal_rule(self):
        node = parse_ast('- ' * 8000 + 'x').contents[0]
        for i in range(8000):
            self.assertEqual(node.type, 'list')
            node = node.contents[0].contents[0]
        self.assertEqual(node.type, 'paragraph')
        self.assertEqual(node.contents, (Text('x'),))
        # The deepest residual line is a thematic break, not another list.
        node = parse_ast('- ' * 200 + '* * *').contents[0]
        for _ in range(200):
            self.assertEqual(node.type, 'list')
            node = node.contents[0].contents[0]
        self.assertEqual(node.type, 'thematic_break')


class InlineAllocationTests(unittest.TestCase):
    def test_large_run_materializes_only_unconsumed_markers(self):
        n = 40000
        nodes = parse_inlines('*' * (2*n+1) + 'x' + '*' * (2*n))
        self.assertEqual(nodes[0], Text('*'))
        node = nodes[1]
        for _ in range(n):
            self.assertEqual(node.type, 'strong_emphasis')
            node = node.contents[0]
        self.assertEqual(node, Text('x'))

    def test_destination_index_is_lazy_and_builds_only_on_overlap(self):
        text = 'a' * 100000 + ')'
        index = DestinationIndex(text)
        self.assertEqual(index.bare_end(0), len(text)-1)
        self.assertIsNone(index._ends)
        text = '[x](' * 16000
        index = DestinationIndex(text)
        self.assertIsNone(index.bare_end(0))
        self.assertIsNone(index._ends)
        self.assertIsNone(index.bare_end(4))
        self.assertIsNotNone(index._ends)
        self.assertIsNone(index.bare_end(8))

    def test_unclosable_brackets_do_not_create_candidates(self):
        source = 'p ' + '<![CDATA[' * 50000
        with patch('mal_markdown.parser.inlines.bracket.BracketStack.push',
                   side_effect=AssertionError('unnecessary bracket')):
            self.assertEqual(parse_inlines(source), (Text(source),))
        nodes = parse_inlines('[ok](/u) *x[*![')
        self.assertEqual(nodes[0].type, 'link')
        self.assertEqual(nodes[2].type, 'emphasis')
        self.assertEqual(nodes[2].contents, (Text('x['),))

    def test_inline_state_cleanup_on_success_and_error(self):
        states = []
        original = InlineState.close
        def close(state):
            original(state)
            states.append(state)
        class BrokenRule:
            def try_parse(self, state, context):
                raise RuntimeError('injected')
        parser = InlineParser()
        with patch.object(InlineState, 'close', close):
            parser.parse('p *a [b')
            parser._rules = (*parser._rules[:-1], BrokenRule())
            with self.assertRaisesRegex(RuntimeError, 'injected'):
                parser.parse('*x')
        self.assertEqual(len(states), 2)
        for state in states:
            self.assertIsNone(state.sequence.head.following)
            self.assertIsNone(state.sequence.tail.previous)
            self.assertIsNone(state.delimiters.first)
            self.assertIsNone(state.delimiters.last)
            self.assertIsNone(state.brackets.peek())
            self.assertEqual(state._text, [])

    def test_block_session_breaks_callback_cycle_on_error(self):
        session = _BlockSession(ParseContext())
        with patch.object(_BlockSession, '_line', side_effect=RuntimeError('injected')):
            with self.assertRaisesRegex(RuntimeError, 'injected'):
                session.parse('x')
        self.assertIsNone(getattr(session.state.on_start, '__self__', None))
        session = _BlockSession(ParseContext())
        session.parse('x')
        self.assertIsNone(getattr(session.state.on_start, '__self__', None))
