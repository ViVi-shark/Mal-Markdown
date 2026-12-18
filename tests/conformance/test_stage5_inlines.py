"""The remaining official examples, completing full-document coverage.

Stage 4's 389 end-to-end cases remain in the suite, rather than running
those same cases a second time. Together the two modules cover all 655 IDs.
"""
import unittest

from mal_markdown.nodes import CodeSpan, Emphasis, Image, Link, SoftBreak, StrongEmphasis, Text
from .test_stage2_blocks import CASES
from .test_stage4_inlines import SELECTED as STAGE4, make_test

_STAGE4_IDS = {case['example'] for case in STAGE4}
SELECTED = [case for case in CASES if case['example'] not in _STAGE4_IDS]

# Existing official examples: HTML alone loses image description markup and
# unencoded destinations, so assert the actual semantic nodes as well.
SEMANTIC_EXPECTATIONS = {
    15: (Text('\\'), Emphasis((Text('emphasis'),))),
    22: (Link(contents=(Text('foo'),), destination='/bar*', title='ti*tle'),),
    23: (Link(contents=(Text('foo'),), destination='/bar*', title='ti*tle'),),
    32: (Link(contents=(Text('foo'),), destination='/föö', title='föö'),),
    33: (Link(contents=(Text('foo'),), destination='/föö', title='föö'),),
    37: (Text('*foo*'), SoftBreak(), Emphasis((Text('foo'),))),
    480: (Emphasis((Text('a '), CodeSpan('*'))),),
    487: (Link(contents=(Text('link'),), destination=''),),
    488: (Link(contents=(Text('link'),), destination=''),),
    489: (Link(contents=(), destination=''),),
    491: (Link(contents=(Text('link'),), destination='/my uri'),),
    505: (Link(contents=(Text('link'),), destination='foo%20bä'),),
    506: (Link(contents=(Text('link'),), destination='"title"'),),
    508: (Link(contents=(Text('link'),), destination='/url', title='title ""'),),
    518: (Link(contents=(Text('link '), Emphasis((Text('foo '), StrongEmphasis((Text('bar'),)),
                                                    Text(' '), CodeSpan('#')))), destination='/uri'),),
    519: (Link(contents=(Image(contents=(Text('moon'),), destination='moon.jpg'),), destination='/uri'),),
    522: (Image(contents=(Text('['), Link(contents=(Text('foo'),), destination='uri1'),
                          Text('](uri2)')), destination='uri3'),),
    529: (Link(contents=(Text('foo'),), destination='/url', title='title'),),
    556: (Link(contents=(Emphasis((Text('foo'),)), Text(' bar')), destination='/url', title='title'),),
    575: (Image(contents=(Text('foo '), Emphasis((Text('bar'),))),
                destination='train.jpg', title='train & tracks'),),
    576: (Image(contents=(Text('foo '), Image(contents=(Text('bar'),), destination='/url')),
                destination='/url2'),),
    577: (Image(contents=(Text('foo '), Link(contents=(Text('bar'),), destination='/url')),
                destination='/url2'),),
    578: (Image(contents=(Text('foo '), Emphasis((Text('bar'),))),
                destination='train.jpg', title='train & tracks'),),
    583: (Image(contents=(), destination='/url'),),
    595: (Text('!'), Link(contents=(Text('foo'),), destination='/url', title='title')),
}


class Stage5OfficialTests(unittest.TestCase):
    pass


for case in SELECTED:
    setattr(Stage5OfficialTests, f'test_example_{case["example"]:03d}',
            make_test(case, extra_expectations=SEMANTIC_EXPECTATIONS))
