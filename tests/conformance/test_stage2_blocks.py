"""Official examples for stage 2; each example is a separately reported test."""

import json
import unittest
from pathlib import Path

from mal_markdown import BlockParser
from mal_markdown.parser.blocks import RawHeading, RawParagraph
from mal_markdown.nodes import CodeBlock, HtmlBlock
from .block_expectations import expected_blocks

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/commonmark/spec-0.31.2.json'
SECTIONS = {'Tabs', 'Thematic breaks', 'ATX headings', 'Setext headings',
            'Indented code blocks', 'Fenced code blocks', 'HTML blocks',
            'Paragraphs', 'Blank lines'}
# These cases need container parsing (stage 3), rather than just root leaves.
DEFERRED = {4, 5, 6, 7, 9, 57, 60, 61, 92, 93, 94, 99, 101, 108, 109, 128, 176, 177}
# Other sections with directly relevant code / raw HTML / heading cases.
EXTRA = {18, 19, 21, 24, 31, 34, 36, 649, 650}
CASES = json.loads(FIXTURE.read_text(encoding='utf-8'))
SELECTED = [c for c in CASES if (c['section'] in SECTIONS and c['example'] not in DEFERRED)
            or c['example'] in EXTRA]


def project(block):
    result = {'type': block.type}
    if isinstance(block, (RawHeading, RawParagraph)):
        result['raw'] = block.raw
    if isinstance(block, RawHeading):
        result['level'] = block.level
    if isinstance(block, (CodeBlock, HtmlBlock)):
        result['text'] = block.text
    if isinstance(block, CodeBlock):
        result['info'] = block.info
    return result


class Stage2OfficialTests(unittest.TestCase):
    pass


def make_test(case):
    def test(self):
        actual = BlockParser().parse(case['markdown'])
        self.assertEqual([project(b) for b in actual.contents], expected_blocks(case),
                         f"CommonMark example {case['example']} ({case['section']})")
    return test


for case in SELECTED:
    setattr(Stage2OfficialTests, f"test_example_{case['example']:03d}", make_test(case))
