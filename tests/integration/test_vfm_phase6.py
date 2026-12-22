"""VFM source-only math and block shortcodes against the pinned 2.7.2 oracle."""
import json
from html import escape
from io import StringIO
import unittest

from mal_markdown import (
    HighlightSession, HtmlRenderer, JsonSerializer, MarkdownParser, UnsupportedNodeError,
    VfmOptions, VfmSafetyOverrides, analyze, highlight, highlight_json, parse, parse_ast,
    parse_blocks, parse_inlines, parse_json, dump_json, render, render_html,
)
from mal_markdown.nodes import CodeBlock, DisplayMath, InlineMath, MathBlock, Shortcode, Text
from mal_markdown.parser import ParseContext
from audits.vfm.compare import output_options
from tests.integration.test_cli import invoke_raw
from tests.integration.test_vfm_phase4 import HtmlEvents
from tests.integration.test_vfm_reference import FIXTURE


# Only the pinned upstream's generated typesetting script is omitted. Raw
# author-supplied HTML, inline math delimiters, and text are not rewritten.
MATHJAX_SCRIPT = ('<script async src="https://cdnjs.cloudflare.com/ajax/libs/mathjax/2.7.9/'
                  'MathJax.js?config=TeX-MML-AM_CHTML"></script>')
BLOCKS = frozenset('html head body title meta script section aside div hr ol ul li p '
                   'blockquote figure figcaption table thead tbody tr th td pre '
                   'h1 h2 h3 h4 h5 h6'.split())


def canonical(html):
    events = HtmlEvents(html).events
    result = []

    def boundary(event):
        return event is None or (event[0] in ('start', 'end') and event[1] in BLOCKS)

    for i, event in enumerate(events):
        if (event[0] == 'text' and not event[2] and not event[1].strip()
                and boundary(events[i - 1] if i else None)
                and boundary(events[i + 1] if i + 1 < len(events) else None)):
            continue
        result.append(event)
    return result


def output(markdown, **kwargs):
    return render(markdown, parse_spec='vfm', spec='vfm',
                  **{'full_document': False, **kwargs})


class VfmPhase6Tests(unittest.TestCase):
    def test_reference_math_and_shortcodes(self):
        cases = json.loads((FIXTURE / 'cases.json').read_text(encoding='utf-8'))
        expected = {r['id']: r['html'] for r in json.loads(
            (FIXTURE / 'expected.json').read_text(encoding='utf-8'))['results'] if 'html' in r}
        tested = 0
        for case in cases:
            if case['group'] not in ('math', 'toc') and case['id'] != 'metadata-math-option':
                continue
            if case['options'].get('mathRenderer') == 'mathml':
                # Temml is an explicit external-processing exclusion.
                continue
            tested += 1
            with self.subTest(case=case['id']):
                reference = expected[case['id']].replace(MATHJAX_SCRIPT, '')
                actual = output(case['markdown'], **output_options(case['options'], 'vfm'))
                self.assertEqual(canonical(actual), canonical(reference))
        self.assertGreaterEqual(tested, 61)

    def test_ast_and_syntax(self):
        source = '\ufeff# 式 $x$\r\n\r\n> $$\r\n>  y+z\r\n> $$\r\n\r\n[[toc level=2]]'
        result = analyze(source, spec='vfm', line_numbers=True)
        document = result.document
        section = document.contents[0]
        self.assertEqual(section.heading[-1], InlineMath('x', line=1))
        self.assertEqual(section.heading_attributes['id'], '式-')
        math = section.contents[0].contents[0].contents[0]
        self.assertEqual(math, DisplayMath('\n y+z\n', line=3))
        shortcode = section.contents[1]
        self.assertIsInstance(shortcode, Shortcode)
        self.assertEqual(shortcode.line, 7)
        self.assertEqual(shortcode.identifier, 'toc')
        self.assertEqual(shortcode.arguments, 'level=2')
        self.assertEqual(result.highlights, highlight(source, spec='vfm'))
        for tag, expected in (
            ('math.inline', ['x']), ('math.display', [' y+z']),
            ('punctuation.math', ['$', '$', '$$', '$$']),
            ('punctuation.shortcode', ['[[', ']]']),
            ('shortcode.identifier', ['toc']), ('shortcode.arguments', ['level=2']),
        ):
            self.assertEqual([source[s.start:s.end] for s in result.highlights if tag in s.tags],
                             expected)
        self.assertEqual(result.document, parse_ast(source, spec='vfm', line_numbers=True))
        stream = StringIO()
        JsonSerializer().dump(document, stream)
        self.assertEqual(json.loads(stream.getvalue()), parse(
            source, spec='vfm', line_numbers=True))
        html = render_html(document, spec='vfm', full_document=False, line_numbers=True)
        self.assertIn('data-source-line="3"', html)
        self.assertIn('<div data-source-line="7"></div>', html)
        self.assertEqual(HtmlRenderer(spec='vfm').document_title(document), '式 $x$')

    def test_math_switch_and_incremental_highlighting(self):
        literal = '$**strong**$ and $$x$$'
        self.assertEqual(output(literal, vfm_options=VfmOptions(math=False)),
                         '<p>$<strong>strong</strong>$ and $$x$$</p>')
        self.assertEqual(parse_ast('$x$', spec='vfm', vfm_math=False).contents[0].contents,
                         (Text('$x$'),))
        self.assertEqual(highlight('$x$', spec='vfm', vfm_math=False), ())
        self.assertFalse(json.loads(highlight_json('$x$', spec='vfm', vfm_math=False))['spans'])
        data = parse(literal, spec='vfm', vfm_math=False)
        self.assertEqual(json.loads(parse_json(literal, spec='vfm', vfm_math=False)), data)
        stream = StringIO()
        dump_json(literal, stream, spec='vfm', vfm_math=False)
        self.assertEqual(json.loads(stream.getvalue()), data)
        session = HighlightSession(spec='vfm')
        for value in ('true', 'false', '"invalid"', 'true'):
            source = f'---\nvfm: {{math: {value}}}\n---\n{literal}'
            expected = highlight(source, spec='vfm')
            self.assertEqual(session.highlight(source), expected)
            self.assertEqual(session.highlight(source, start=source.index(literal)),
                             highlight(source, spec='vfm', start=source.index(literal)))
        document = parse_ast('$x$ $$y$$', spec='vfm')
        self.assertEqual(render_html(document, spec='vfm', full_document=False,
                                     vfm_options=VfmOptions(math=False)), '<p>$x$ $$y$$</p>')
        ctx = ParseContext(spec='vfm', vfm_math=False)
        parse_blocks('---\nvfm: {math: true}\n---\n$x$', context=ctx)
        self.assertIsInstance(parse_inlines('$x$', context=ctx)[0], InlineMath)
        parse_blocks('plain', context=ctx)
        self.assertEqual(parse_inlines('$x$', context=ctx), (Text('$x$'),))
        for call in (lambda: VfmOptions(math='false'), lambda: MarkdownParser(vfm_math=1),
                     lambda: parse_ast('$x$', vfm_math=False)):
            with self.assertRaises((TypeError, ValueError)):
                call()

    def test_math_renderer_and_safe_fallback(self):
        seen = []

        def typeset(text, *, display, line):
            seen.append((text, display, line))
            return f'<i>{escape(text)}</i>'

        source = '$x<y$\n\n$$\na>b\n$$'
        renderer = HtmlRenderer(spec='vfm', math_renderer=typeset, line_numbers=True)
        doc = parse_ast(source, spec='vfm', line_numbers=True)
        self.assertEqual(renderer.render(doc, full_document=False),
                         '<p data-source-line="1"><i>x&lt;y</i></p>'
                         '<p data-source-line="3"><i>\na&gt;b\n</i></p>')
        self.assertEqual(seen, [('x<y', False, 1), ('\na>b\n', True, 3)])
        seen.clear()
        self.assertEqual(output(source, math_renderer=typeset, vfm_options=VfmOptions(math=False)),
                         '<p>$x&lt;y$</p><p>$$\na&gt;b\n$$</p>')
        self.assertEqual(seen, [])
        html = output('$<script>alert(1)</script>$', full_document=True,
                      vfm_safety_overrides=VfmSafetyOverrides(allow_scripts=True))
        self.assertNotIn('<script', html)
        self.assertNotIn('MathJax.js', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('data-math-typeset="true"', html)
        with self.assertRaises(TypeError):
            output('$x$', math_renderer=lambda *args, **kwargs: 5)
        yaml = '---\nvfm: {mathRenderer: mathml}\n---\n$x$'
        self.assertIn('mathml', parse(yaml, spec='vfm')['front_matter']['text'])
        self.assertNotIn('<math>', output(yaml))

    def test_shortcodes_and_profile_isolation(self):
        # Unknown commands are parsed (source/JSON retained) but never executed.
        source = '[[toc a="<script>"]]text\n\n[[unknown]]\n\n[[toc]]'
        doc = parse_ast(source, spec='vfm')
        self.assertEqual(doc.contents[0].arguments, 'a="<script>"')
        self.assertEqual(render_html(doc, spec='vfm', full_document=False),
                         '<div></div><p>text</p><div></div>')
        for spec in ('commonmark', 'gfm', 'gfm-on-github'):
            other = parse_ast('[[toc]]', spec=spec)
            self.assertNotIsInstance(other.contents[0], Shortcode)
            with self.assertRaises(UnsupportedNodeError):
                render_html(doc, spec=spec, full_document=False, unsupported='error')
        self.assertIsInstance(parse_ast('$$x$$', spec='gfm-on-github').contents[0], MathBlock)
        self.assertIsInstance(parse_ast('```math\nx\n```', spec='vfm').contents[0], CodeBlock)
        self.assertIsInstance(parse_inlines('$$x$$', spec='vfm')[0], DisplayMath)
        self.assertEqual(output('[[toc]]\n---'),
                         '<section class="level2"><h2 id="toc">[[toc]]</h2></section>')
        self.assertEqual(output('x\n[[toc]]\ny'), '<p>x\n[[toc]]\ny</p>')
        self.assertEqual(output('[[toc]]\n[[unknown]]'), '<div></div>')
        self.assertEqual(output('[[toc]]\n\n[[toc]]'), '<div></div><div></div>')
        self.assertEqual(output('[[toc\n\nfoo]]'), '<div></div>')

    def test_cli(self):
        for command, opts in (
            ('render', ('--parse-spec', 'vfm', '--spec', 'vfm', '--fragment', '--no-math')),
            ('parse', ('--spec', 'vfm', '--no-math')),
            ('highlight', ('--spec', 'vfm', '--no-math')),
        ):
            proc = invoke_raw(command, *opts, data=b'$x$')
            self.assertEqual(proc.returncode, 0, proc.stderr)
            if command == 'parse':
                self.assertEqual(json.loads(proc.stdout), parse('$x$', spec='vfm', vfm_math=False))
            elif command == 'highlight':
                self.assertFalse(json.loads(proc.stdout)['spans'])
            else:
                self.assertEqual(proc.stdout.decode(), '<p>$x$</p>')
        self.assertNotEqual(invoke_raw('parse', '--no-math', data=b'x').returncode, 0)

    def test_large_failed_markers(self):
        source = ('[[\n\n' * 1000).rstrip()
        self.assertEqual(len(parse_ast(source, spec='vfm').contents), 1000)
        self.assertEqual(parse_inlines('$' * 10000, spec='vfm'), (Text('$' * 10000),))
        self.assertEqual(parse_inlines('$ x ' * 10000, spec='vfm'), (Text(('$ x ' * 10000).strip()),))
