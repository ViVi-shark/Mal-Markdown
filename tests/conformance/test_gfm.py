"""The published 0.29-gfm specification, including the shared grammar."""
import io
import json
from pathlib import Path
import unittest

from mal_markdown import dump_json, parse_ast, parse_json
from .html_oracle import project_html
from .json_assertions import assert_json_api
from .test_stage4_inlines import assert_coalesced, assert_no_nested_links

CASES = json.loads((Path(__file__).parents[1] / 'fixtures/gfm/spec-0.29-gfm.json')
                   .read_text(encoding='utf-8'))


# The base HTML-block and angle-autolink chapters demonstrate their own
# grammar without the later 6.9 / 6.11 extensions. Keep those original HTML
# strings intact and also verify the exact combined output independently.
FILTERED_BLOCKS = {140, 141, 142, 145, 147}
EXTENDED_LINKS = {
    617: '<p>&lt; <a href="http://foo.bar">http://foo.bar</a> &gt;</p>\n',
    620: '<p><a href="http://example.com">http://example.com</a></p>\n',
    621: '<p><a href="mailto:foo@bar.example.com">foo@bar.example.com</a></p>\n',
}


def combined_html(case):
    if case['example'] in FILTERED_BLOCKS:
        return (case['html'].replace('<script', '&lt;script').replace('</script', '&lt;/script')
                .replace('<style', '&lt;style').replace('</style', '&lt;/style'))
    return EXTENDED_LINKS.get(case['example'], case['html'])


class GfmExamples(unittest.TestCase):
    pass


def make_test(case):
    def test(self):
        source = case['markdown']
        document = parse_ast(source, spec='gfm')
        if case['example'] in FILTERED_BLOCKS or case['example'] in EXTENDED_LINKS:
            self.assertEqual(project_html(parse_ast(source, spec='commonmark')), case['html'])
        self.assertEqual(project_html(document), combined_html(case))
        assert_no_nested_links(self, document)
        assert_coalesced(self, document)
        assert_json_api(self, source, document, spec='gfm')
        sink = io.StringIO()
        dump_json(source, sink, spec='GFM')
        self.assertEqual(sink.getvalue(), parse_json(source, spec='gfm'))
    return test


for case in CASES:
    setattr(GfmExamples, f'test_example_{case["example"]:03d}', make_test(case))
