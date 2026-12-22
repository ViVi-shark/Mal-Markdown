"""GitHub Docs examples and interaction with the existing GFM grammar."""
import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor

from mal_markdown import (
    MarkdownParser, MarkdownSpec, dump_json, parse, parse_ast, parse_blocks,
    parse_inlines, parse_json,
)
from mal_markdown.nodes import (
    Alert, BlockQuote, CodeBlock, CodeSpan, Emoji, FootnoteDefinition, FootnoteReference,
    HardBreak, Heading, InlineMath, Link, MathBlock, Paragraph, Section, SourceSpan,
    StrongEmphasis, Text,
)
from mal_markdown.parser import ParseContext
from mal_markdown.parser.blocks import RawAlert, RawFootnoteDefinition
from tests.conformance.test_gfm import CASES
from tests.integration.test_cli import invoke

SPEC = MarkdownSpec.GFM_ON_GITHUB
SAMPLE = ('# $x$ :+1:\n\n> [!TIP]\n> **abc**[^1]\n\n'
          '- [x] ~~old~~\n\n$$z$$\n\n[^1]: :shipit:')


def blocks(text):
    return parse_ast(text, spec=SPEC).contents


def inline(text):
    return parse_inlines(text, spec=SPEC)


class GitHubTests(unittest.TestCase):
    def test_api_cli_and_json(self):
        data = parse(SAMPLE, spec='GFM on GitHub')
        self.assertEqual(data, parse(SAMPLE, spec='gfm_on_github'))
        self.assertEqual(data, json.loads(parse_json(SAMPLE, spec=SPEC)))
        buf = io.StringIO()
        dump_json(SAMPLE, buf, spec='gfm-on-github', indent=2)
        result = invoke('--spec', 'gfm-on-github', '--pretty', data=SAMPLE.encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode(), buf.getvalue() + '\n')
        section, = data['contents']
        self.assertEqual(section['heading'][0], {'type': 'inline_math', 'text': 'x'})
        self.assertEqual(section['contents'][0]['kind'], 'tip')
        self.assertTrue(section['contents'][1]['contents'][0]['checked'])
        self.assertEqual(section['contents'][2], {'type': 'math_block', 'text': 'z'})
        self.assertEqual(data['footnotes'][0]['label'], '1')

    def test_published_gfm_examples_and_empty_front_matter(self):
        for case in CASES:
            with self.subTest(example=case['example']):
                source = case['markdown']
                if source == '---\n---\n':
                    self.assertEqual(parse(source, spec='gfm')['contents'],
                                     [{'type': 'thematic_break'}] * 2)
                    self.assertEqual(parse(source, spec=SPEC), {
                        'type': 'root', 'contents': [],
                        'front_matter': {'type': 'github_yaml_front_matter', 'text': '', 'data': {}},
                    })
                else:
                    self.assertEqual(parse_json(source, spec=SPEC),
                                     parse_json(source, spec='gfm'))

    def test_modes_isolated(self):
        parser = MarkdownParser(spec=SPEC)
        sources = [(s, mode) for s in (SAMPLE, '[^1]', ':+1:') for mode in MarkdownSpec] * 6
        with ThreadPoolExecutor(max_workers=4) as pool:
            actual = list(pool.map(lambda pair: parser.parse(pair[0], spec=pair[1]), sources))
        self.assertEqual(actual, [parse_ast(s, spec=mode) for s, mode in sources])
        self.assertEqual(parser.parse(SAMPLE), parse_ast(SAMPLE, spec=SPEC))
        for mode in ('commonmark', 'gfm'):
            self.assertEqual(parse_inlines('$x$ :shipit:', spec=mode), (Text('$x$ :shipit:'),))
            self.assertIsInstance(parse_ast('> [!NOTE]\n> abc', spec=mode).contents[0], BlockQuote)
            self.assertIsInstance(parse_ast('```math\nx\n```', spec=mode).contents[0], CodeBlock)
            self.assertIsInstance(parse_ast('[^x]\n\n[^x]: /a', spec=mode)
                                  .contents[0].contents[0], Link)

    def test_footnote_scope_and_repetition(self):
        doc = parse_ast('[^n]: first\n\n# A[^N]\n\n[^n][^n] and [^missing]\n\n# B\n\n[^n]', spec=SPEC)
        definition, = doc.footnotes
        a, b = doc.contents
        self.assertEqual(definition, FootnoteDefinition(label='n', contents=(
            Paragraph((Text('first'),)),)))
        self.assertEqual(a.heading[-1], FootnoteReference('n'))
        self.assertEqual(a.contents[0].contents, (FootnoteReference('n'), FootnoteReference('n'),
                                                   Text(' and [^missing]')))
        self.assertEqual(b.contents[0].contents, (FootnoteReference('n'),))
        self.assertEqual(blocks('[^n]'), (Paragraph((Text('[^n]'),)),))

    def test_footnote_label_unicode_spaces(self):
        for label in ('資料\u3000A', '資料\u00a0A', '資料\u2009A', '\u3000'):
            with self.subTest(label=label):
                source = f'[^{label}]\n\n[^{label}]: note'
                doc = parse_ast(source, spec=SPEC)
                self.assertEqual(doc.contents[0].contents, (FootnoteReference(label),))
                self.assertEqual(doc.footnotes[0].label, label)
                self.assertEqual(doc.link_definitions, ())
                for mode in ('commonmark', 'gfm'):
                    self.assertIsInstance(parse_ast(source, spec=mode).contents[0].contents[0], Link)

    def test_footnote_label_ascii_whitespace(self):
        for space in (' ', '\t', '\n', '\r', '\r\n'):
            with self.subTest(space=space):
                label = f'a{space}b'
                source = f'[^{label}]\n\n[^{label}]: /url'
                doc = parse_ast(source, spec=SPEC)
                self.assertEqual(doc.footnotes, ())
                self.assertEqual(doc, parse_ast(source, spec='gfm'))
                self.assertEqual(doc.link_definitions[0].destination, '/url')

    def test_footnote_reference_padding_and_distinct_spaces(self):
        doc = parse_ast('[^ a\u3000b\t][^A\u00a0B]\n\n'
                        '[^A\u3000B]: first\n\n[^A\u00a0B]: second', spec=SPEC)
        self.assertEqual(doc.contents[0].contents, (
            FootnoteReference('A\u3000B'), FootnoteReference('A\u00a0B')))

    def test_footnote_definition_ends_at_first_closing_bracket(self):
        doc = parse_ast('[^a[b]\n\n[^a[b]: note', spec=SPEC)
        self.assertEqual(doc.footnotes[0].label, 'a[b')
        self.assertEqual(doc.contents[0].contents, (Text('[^a[b]'),))
        self.assertEqual(parse_ast('[^a]b]: note', spec=SPEC).footnotes, ())

    def test_footnote_body_and_multiline(self):
        text = ('Note[^注].\n\n[^注]: **one**  \ntwo\n\n    more $x$\n\n'
                '    - [x] done\n\n[^2]: other\n\nend')
        doc = parse_ast(text, spec=SPEC)
        p, end = doc.contents
        note, other = doc.footnotes
        self.assertEqual(p.contents[1], FootnoteReference('注'))
        self.assertEqual(note.contents[0].contents,
                         (StrongEmphasis((Text('one'),)), HardBreak(), Text('two')))
        self.assertEqual(note.contents[1].contents[-1], InlineMath('x'))
        self.assertTrue(note.contents[2].contents[0].checked)
        self.assertEqual(other.label, '2')
        self.assertEqual(end, Paragraph((Text('end'),)))

    def test_two_phase_context(self):
        ctx = ParseContext(spec=SPEC)
        raw = parse_blocks('> [!NOTE]\n> [^a]\n\n[^a]: [key]\n\n[key]: /x', context=ctx)
        self.assertIsInstance(raw.contents[0], RawAlert)
        self.assertIsInstance(raw.footnotes[0], RawFootnoteDefinition)
        self.assertEqual(parse_inlines('[^a]', context=ctx), (FootnoteReference('a'),))
        self.assertEqual(parse_inlines('[key]', context=ctx)[0].destination, '/x')
        self.assertIsNone(ctx.references.resolve('^a'))
        with self.assertRaises(ValueError):
            parse_inlines('[^a]', context=ctx, spec='gfm')

    def test_alerts_and_sections(self):
        for kind in ('NOTE', 'TIP', 'IMPORTANT', 'WARNING', 'CAUTION'):
            source = f'# Intro\n\n> [!{kind}]\n> # Title\n>\n> **x**\n\n## Next'
            root, = blocks(source)
            alert, sub = root.contents
            self.assertIsInstance(sub, Section)
            self.assertEqual(alert, Alert(kind=kind.lower(), contents=(
                Heading(level=1, contents=(Text('Title'),)),
                Paragraph((StrongEmphasis((Text('x'),)),)))))
            self.assertEqual(alert.source, SourceSpan(source.index('>'), source.index('\n##')))

    def test_ordinary_and_nested_quotes(self):
        for source in ('> [!UNKNOWN]\n> text', '> [!TIP] same line', '> prefix\n> [!NOTE]',
                       '- > [!NOTE]\n  > message', '> > [!NOTE]\n> > message',
                       '> `[!NOTE]`', '> \\[!TIP]'):
            self.assertEqual(parse(source, spec=SPEC), parse(source, spec='gfm'))
        outer, = blocks('> [!NOTE]\n> > [!TIP]\n> > x')
        self.assertIsInstance(outer.contents[0], BlockQuote)

    def test_math_is_opaque(self):
        body = r'\frac{a_1}{b} *z* :heart: [^a] \&amp; <i> \$'
        for left, right in [('$', '$'), ('$`', '`$')]:
            self.assertEqual(inline(left + body + right), (InlineMath(body),))
        self.assertEqual(inline('$` a $ b `$'), (InlineMath(' a $ b '),))
        self.assertEqual(inline('$x$$y$'), (InlineMath('x'), InlineMath('y')))
        self.assertEqual(inline('**$z$**'), (StrongEmphasis((InlineMath('z'),)),))
        self.assertEqual(inline(r'\$x$ and $y$'), (Text('$x$ and '), InlineMath('y')))
        self.assertEqual(inline('$5 and $10'), (Text('$5 and $10'),))
        self.assertEqual(inline('<span>$</span> $z$')[-1], InlineMath('z'))

    def test_display_math(self):
        body = r'\sum_{i=0}^{n} a_i + \$ :shipit: &gt;'
        for source in ('$$' + body + '$$', '$$\n' + body + '\n$$',
                       '```math\n' + body + '\n```'):
            math, = blocks(source)
            self.assertEqual(math, MathBlock(body))
            self.assertEqual(math.source, SourceSpan(0, len(source)))
        self.assertEqual(blocks('Title\\\n$$a$$'), (Paragraph((Text('Title'),)), MathBlock('a')))
        body = ' a  \n\n# x\n- [x] done\n[^n]: value\n\\end{cases}'
        self.assertEqual(blocks('$$\n' + body + '\n$$'), (MathBlock(body),))
        self.assertEqual(blocks('> $$\n> a\n> b\n> $$'), (BlockQuote((MathBlock('a\nb'),)),))
        self.assertEqual(blocks('$$\r\na\r\nb\r\n$$'), (MathBlock('a\nb'),))

    def test_display_lookahead_rollback(self):
        p, title = blocks('$$open\n\n# title\n\n$$a$$\n$$\nb\n$$\nend')
        self.assertEqual(p, Paragraph((Text('$$open'),)))
        self.assertEqual(title.contents, (MathBlock('a'), MathBlock('b'), Paragraph((Text('end'),))))
        first, second = blocks('> $$\n> x\n\n$$ok$$')
        self.assertIsInstance(first, BlockQuote)
        self.assertEqual(second, MathBlock('ok'))

    def test_literal_and_unclosed_forms(self):
        self.assertEqual(inline('`$x$ :smile: [^a]`'), (CodeSpan('$x$ :smile: [^a]'),))
        for source in ('$$oops\n# Title', '$x', '$$x$$ trailing', '    $$x$$',
                       '```python\n$$a$$\n[^a]: :shipit:\n```', '<div>\n:heart: $x$\n</div>',
                       '> $$\n\n# outside', '\\:smile:'):
            self.assertEqual(parse(source, spec=SPEC), parse(source, spec='gfm'))

    def test_emoji_aliases(self):
        self.assertEqual(inline(':+1::shipit::heart::woman_technologist::octocat:'),
                         tuple(Emoji(name) for name in ('+1','shipit','heart','woman_technologist','octocat')))
        self.assertEqual(inline('😃 :unknown_code: :smile'), (Text('😃 :unknown_code: :smile'),))
        self.assertEqual(inline('[⭐ :star:](/:heart:)')[0].destination, '/:heart:')

    def test_gfm_table_cells(self):
        doc = parse_ast('A|B\n-|-\n$x$|:heart:[^1]\n\n[^1]: ~~text~~', spec=SPEC)
        table, = doc.contents
        note, = doc.footnotes
        left, right = table.contents[1].contents
        self.assertEqual(left.contents, (InlineMath('x'),))
        self.assertEqual(right.contents, (Emoji('heart'), FootnoteReference('1')))
        self.assertEqual(note.contents[0].contents[0].type, 'strikethrough')

    def test_manual_asts(self):
        for constructor in (InlineMath, MathBlock, Emoji, FootnoteReference):
            with self.assertRaises(ValueError):
                constructor('\ud800')
            with self.assertRaises(TypeError):
                constructor(42)
        with self.assertRaises(ValueError):
            Alert(kind='error')
        with self.assertRaises(ValueError):
            FootnoteDefinition(label='')
        with self.assertRaises(TypeError):
            Alert(kind='tip', contents=(Text('oops'),))
