"""Additional official block cases, projected from their expected HTML.

Inline source and definitions that cannot be reconstructed from rendered HTML
are annotated by official example number. No additional Markdown fixtures.
"""
import re
import unittest
from html import unescape

from mal_markdown import parse_blocks
from mal_markdown.parser.blocks import RawBlockQuote, RawList, RawListItem
from mal_markdown.parser.common.references import ReferenceDefinition
from .test_stage2_blocks import CASES, SELECTED, project as leaf_project
from . import reference_expectations as extra_references

PREVIOUS = {c['example'] for c in SELECTED}
SELECTED = [c for c in CASES if c['example'] not in PREVIOUS and
            (1 <= c['example'] <= 11 or 43 <= c['example'] <= 328
             or c['example'] in {23, 33, 38, 42}
             or c['example'] in extra_references.RAW_INLINE)]
# Rendered inline text loses link syntax, escapes, entity spellings, etc.
# Values in traversal order, one entry per paragraph or heading.
RAW_INLINE = {
    23: ['[foo]'], 33: ['[foo]'], 38: ['&#42; foo', 'foo'],
    194: ['[foo]'], 195: ['[foo]'], 196: [r'[Foo*bar\]]'],
    197: ['[Foo bar]'], 198: ['[foo]'], 200: ['[foo]'], 202: ['[foo]'],
    203: ['[foo]: <bar>(baz)', '[foo]'], 204: ['[foo]'], 205: ['[foo]'],
    206: ['[foo]'], 207: ['[Foo]'], 208: ['[αγω]'],
    216: ['[Foo]', 'bar'], 217: ['bar', '[foo]'], 218: ['===\n[foo]'],
    219: ['[foo],\n[bar],\n[baz]'], 220: ['[foo]'],
}
# Raw HTML in container examples: exact literal substring of expected HTML.
RAW_HTML = {176: ['<div>\nfoo\n'], 177: ['<div>\n'],
            310: ['<!-- -->\n'], 311: ['<!-- -->\n']}
# Labels aren't emitted in the official HTML. Annotate normalized keys and
# values for every definition present in the selected cases, including unused.
REFERENCES = {
    23: {'foo': ('/bar*', 'ti*tle')}, 33: {'foo': ('/föö', 'föö')},
    194: {'foo': ('/url', 'title')}, 195: {'foo': ('/url', 'the title')},
    196: {r'foo*bar\]': ('my_(url)', 'title (with parens)')},
    197: {'foo bar': ('my url', 'title')},
    198: {'foo': ('/url', '\ntitle\nline1\nline2\n')},
    200: {'foo': ('/url', None)}, 202: {'foo': ('', None)},
    204: {'foo': (r'/url\bar*baz', 'foo"bar\\baz')},
    205: {'foo': ('url', None)}, 206: {'foo': ('first', None)},
    207: {'foo': ('/url', None)}, 208: {'αγω': ('/φου', None)},
    209: {'foo': ('/url', None)}, 210: {'foo': ('/url', None)},
    212: {'foo': ('/url', None)}, 216: {'foo': ('/url', None)},
    217: {'foo': ('/url', None)}, 218: {'foo': ('/url', None)},
    219: {'foo': ('/foo-url', 'foo'), 'bar': ('/bar-url', 'bar'),
          'baz': ('/baz-url', None)}, 220: {'foo': ('/url', None)},
    319: {'ref': ('/url', None)},
}


RAW_INLINE.update(extra_references.RAW_INLINE)
REFERENCES.update(extra_references.REFERENCES)


class ExpectedTree:
    """Read the renderer's block tags; raw HTML is explicitly disambiguated."""
    def __init__(self, case):
        self.html = case['html']
        self.pos = 0
        self.raw = iter(RAW_INLINE[case['example']]) if case['example'] in RAW_INLINE else None
        self.literals = list(RAW_HTML.get(case['example'], ()))

    def take(self, token):
        if self.html.startswith(token, self.pos):
            self.pos += len(token)
            return True
        return False

    def require(self, token):
        if not self.take(token):
            raise AssertionError(f'expected {token!r} at {self.pos}: {self.html[self.pos:]!r}')

    def inline(self, text):
        if self.raw is not None:
            return next(self.raw)
        if '<' in text:
            raise AssertionError(f'inline source annotation required: {text!r}')
        return unescape(text)

    def blocks(self, closing='', tight=False):
        result = []
        while self.pos < len(self.html):
            if closing and self.html.startswith(closing, self.pos):
                break
            if self.literals and self.take(self.literals[0]):
                result.append({'type': 'html_block', 'text': self.literals.pop(0)})
                continue
            if self.take('<blockquote>\n'):
                result.append({'type': 'block_quote', 'contents': self.blocks('</blockquote>\n')})
                self.require('</blockquote>\n')
                continue
            match = re.match(r'<(ul|ol)(?: start="([0-9]+)")?>\n', self.html[self.pos:])
            if match:
                self.pos += len(match[0])
                items = []
                loose = False
                while self.take('<li>'):
                    self.take('\n')
                    children = self.blocks('</li>\n', tight=True)
                    self.require('</li>\n')
                    # Paragraph tags directly within an item indicate loose.
                    for child in children:
                        if child.pop('_explicit', False):
                            loose = True
                    items.append({'type': 'list_item', 'contents': children})
                self.require(f'</{match[1]}>\n')
                result.append({'type': 'list', 'contents': items, 'ordered': match[1] == 'ol',
                               'start': int(match[2] or 1) if match[1] == 'ol' else None,
                               'tight': not loose})
                continue
            if self.take('<hr />\n'):
                result.append({'type': 'thematic_break'})
                continue
            match = re.match(r'<pre><code(?: class="language-([^"]*)")?>(.*?)</code></pre>\n',
                             self.html[self.pos:], re.S)
            if match:
                self.pos += len(match[0])
                result.append({'type': 'code_block', 'text': unescape(match[2]),
                               'info': unescape(match[1]) if match[1] is not None else None})
                continue
            match = re.match(r'<(p|h[1-6])>(.*?)</\1>\n', self.html[self.pos:], re.S)
            if match:
                self.pos += len(match[0])
                block = {'type': 'paragraph' if match[1] == 'p' else 'heading',
                         'raw': self.inline(match[2])}
                if match[1] != 'p':
                    block['level'] = int(match[1][1])
                elif tight:
                    block['_explicit'] = True
                result.append(block)
                continue
            if tight:
                # Direct text in a tight list item, stopping at a block tag.
                end = re.search(r'\n(?=<(?:ul|ol|blockquote|pre|h[1-6]|hr|p)(?:[ >]))|(?=</li>\n)',
                                self.html[self.pos:])
                if end is None or end.start() == 0:
                    raise AssertionError(f'cannot classify tight list content at {self.pos}')
                text = self.html[self.pos:self.pos+end.start()]
                self.pos += end.end()
                result.append({'type': 'paragraph', 'raw': self.inline(text)})
                continue
            raise AssertionError(f'unclassified block at {self.pos}: {self.html[self.pos:]!r}')
        return result

    def parse(self):
        tree = self.blocks()
        if self.pos != len(self.html) or self.literals:
            raise AssertionError('unconsumed expected HTML')
        if self.raw is not None and next(self.raw, None) is not None:
            raise AssertionError('unused inline annotation')
        return tree


def project(block):
    if isinstance(block, (RawBlockQuote, RawListItem, RawList)):
        result = {'type': block.type, 'contents': [project(b) for b in block.contents]}
        if isinstance(block, RawList):
            result.update(ordered=block.ordered, start=block.start, tight=block.tight)
        return result
    return leaf_project(block)


class Stage3OfficialTests(unittest.TestCase):
    pass


def make_test(case):
    def test(self):
        number = case['example']
        doc = parse_blocks(case['markdown'])
        expected = ExpectedTree(case).parse()
        self.assertEqual([project(b) for b in doc.contents], expected)
        self.assertEqual(dict(doc.references), {label: ReferenceDefinition(*value)
                         for label, value in REFERENCES.get(number, {}).items()})
    return test


for case in SELECTED:
    setattr(Stage3OfficialTests, f'test_example_{case["example"]:03d}', make_test(case))
