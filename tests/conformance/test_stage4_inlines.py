"""Official examples fully evaluable without compound inline parsing."""
import unittest

from mal_markdown import parse_ast
from mal_markdown.nodes import CodeSpan, HardBreak, HtmlInline, Link, Section, SoftBreak, Text
from .html_oracle import project_html
from .json_assertions import assert_json_api
from .test_stage2_blocks import CASES

# These early examples explicitly require an emphasis node or a non-autolink
# link. The remaining examples in those sections are tested end-to-end.
DEFERRED = {15, 22, 23, 32, 33, 37, 56, 66, 80, 81, 82, 148, 152, 155,
            168, 169, 170, 178, 179, 190, 194, 195, 196, 197, 198, 200,
            202, 204, 205, 206, 207, 208, 216, 217, 218, 219, 220, 641, 642}
# Precedence cases in compound sections whose expected output uses only
# basic nodes; re-run them after compound rules are implemented in stage 5.
EXTRA = {477, 478, 479, 482, 483, 493, 495, 496, 526, 527, 528, 538, 539, 540,
         547, 565, 594}
SELECTED = [c for c in CASES if (c['example'] <= 351 or c['example'] >= 596
                                or c['example'] in EXTRA)
            and c['example'] not in DEFERRED]

# Extra semantic assertions for information that the official HTML cannot
# uniquely encode. These are annotations of the same official cases, not
# duplicate independent Markdown scenarios.
INLINE_EXPECTATIONS = {
    16: (Text('foo'), HardBreak(), Text('bar')),
    20: (Link(contents=(Text('https://example.com?find=\\*'),),
              destination='https://example.com?find=\\*'),),
    39: (Text('foo\n\nbar'),),
    40: (Text('\tfoo'),),
    329: (CodeSpan('hi'), Text('lo`')),
    336: (CodeSpan('\xa0'), SoftBreak(), CodeSpan('  ')),
    346: (HtmlInline('<a href="`">'), Text('`')),
    605: (Link(contents=(Text('https://example.com/\\[\\'),),
               destination='https://example.com/\\[\\'),),
    606: (Link(contents=(Text('foo@bar.example.com'),),
               destination='mailto:foo@bar.example.com'),),
    615: (HtmlInline('<a>'), HtmlInline('<bab>'), HtmlInline('<c2c>')),
    617: (HtmlInline('<a  />'), HtmlInline('<b2\ndata="foo" >')),
    636: (Text('foo'), HardBreak(), Text('baz')),
    645: (HtmlInline('<a href="foo  \nbar">'),),
    646: (HtmlInline('<a href="foo\\\nbar">'),),
    651: (Text('foo'), SoftBreak(), Text('baz')),
    652: (Text('foo'), SoftBreak(), Text('baz')),
}


class Stage4OfficialTests(unittest.TestCase):
    pass


def assert_coalesced(test, node):
    for children in (getattr(node, 'heading', ()), getattr(node, 'contents', ())):
        for left, right in zip(children, children[1:]):
            test.assertFalse(isinstance(left, Text) and isinstance(right, Text))
        for child in children:
            assert_coalesced(test, child)


def assert_no_nested_links(test, node, in_link=False):
    if isinstance(node, Link):
        test.assertFalse(in_link, 'semantic links must not contain links')
        in_link = True
    for children in (getattr(node, 'heading', ()), getattr(node, 'contents', ())):
        for child in children:
            assert_no_nested_links(test, child, in_link)


def make_test(case, *, extra_expectations=None):
    def test(self):
        document = parse_ast(case['markdown'])
        self.assertEqual(project_html(document), case['html'])
        assert_json_api(self, case['markdown'], document)
        assert_coalesced(self, document)
        assert_no_nested_links(self, document)
        expected = (extra_expectations or {}).get(case['example'], INLINE_EXPECTATIONS.get(case['example']))
        if expected is not None:
            first = document.contents[0]
            actual = first.heading if isinstance(first, Section) else first.contents
            self.assertEqual(actual, expected)
    return test


for case in SELECTED:
    setattr(Stage4OfficialTests, f'test_example_{case["example"]:03d}', make_test(case))
