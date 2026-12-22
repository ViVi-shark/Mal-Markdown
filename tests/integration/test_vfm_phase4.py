"""Phase 4: compare VFM figure, code caption and table projections offline."""
from io import StringIO
from html.parser import HTMLParser
import json
import re
import unittest

from mal_markdown import (
    HighlightSession, JsonSerializer, UnsupportedNodeError, VfmOptions,
    VfmSafetyOptions, analyze, highlight, parse, parse_ast, render, render_html,
)
from mal_markdown.nodes import CodeBlock, Image
from tests.integration.test_cli import invoke_raw
from tests.integration.test_vfm_reference import FIXTURE
from audits.vfm.compare import output_options


_BLOCK = {'ul', 'ol', 'li', 'p', 'figure', 'figcaption', 'pre', 'table',
          'thead', 'tbody', 'tr', 'th', 'td'}


class HtmlEvents(HTMLParser):
    """Ignore only block formatting and attr order, not inline or code content."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.events = []
        self.in_code = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.events.append(('start', tag, tuple(sorted(attrs))))
        if tag == 'pre':
            self.in_code = True

    def handle_endtag(self, tag):
        if tag == 'pre':
            self.in_code = False
        self.events.append(('end', tag))

    def handle_data(self, data):
        if self.events and self.events[-1][0] == 'text':
            self.events[-1] = ('text', self.events[-1][1] + data, self.in_code)
        else:
            self.events.append(('text', data, self.in_code))

    def handle_comment(self, data):
        self.events.append(('comment', data))

    def canonical(self):
        def boundary(event):
            return (event is None or
                    event[0] in ('start', 'end') and event[1] in _BLOCK | {'input'})
        result = []
        for i, event in enumerate(self.events):
            if (event[0] == 'text' and not event[2] and not event[1].strip()
                    and boundary(self.events[i-1] if i else None)
                    and boundary(self.events[i+1] if i+1 < len(self.events) else None)):
                continue
            result.append(event)
        return result


def output(markdown, **kwargs):
    return render(markdown, parse_spec='vfm', spec='vfm',
                  **{'full_document': False, **kwargs})


class VfmPhase4Tests(unittest.TestCase):
    def test_reference(self):
        cases = json.loads((FIXTURE / 'cases.json').read_text(encoding='utf-8'))
        expected = {r['id']: r['html'] for r in json.loads(
            (FIXTURE / 'expected.json').read_text(encoding='utf-8'))['results'] if 'html' in r}
        for case in cases:
            if case['group'] not in ('figure', 'code', 'table'):
                continue
            name = case['id']
            with self.subTest(case=name):
                reference = expected[name]
                if case['group'] == 'code':
                    # Prism output is intentionally excluded; preserve code text and all
                    # remaining elements/attributes. No other inline spans are stripped.
                    reference = re.sub(r'<span class="token[^"]*">|</span>', '', reference)
                if name == 'image-caption-markdown':
                    # Math parsing is a later phase; Ruby and strong must already match.
                    reference = reference.replace(
                        '<span class="math inline" data-math-typeset="true">\\(x\\)</span>',
                        '$x$').replace('\\(x\\)', '$x$')
                actual = output(case['markdown'], **output_options(case['options'], 'vfm'))
                self.assertEqual(HtmlEvents(actual).canonical(),
                                 HtmlEvents(reference).canonical())

    def test_figure_ast_and_serialization(self):
        source = '![**字** {語|ご}](img){#id}\r\n\r\n![**ref**][r]\r\n\r\n[r]: /x'
        result = analyze(source, spec='vfm', line_numbers=True)
        image = result.document.contents[0].contents[0]
        self.assertIsInstance(image, Image)
        self.assertEqual(image.alt_text, '**字** {語|ご}')
        self.assertEqual(image.attributes, {'id': 'id'})
        self.assertEqual(image.line, 1)
        self.assertIsNone(image.caption_contents[0].line)
        ref = result.document.contents[1].contents[0]
        self.assertTrue(ref.reference)
        self.assertIsNone(ref.caption_contents)
        serializer = JsonSerializer()
        stream = StringIO()
        serializer.dump(result.document, stream)
        self.assertEqual(json.loads(stream.getvalue()), serializer.to_dict(result.document))
        data = parse(source, spec='vfm', line_numbers=True)['contents'][0]['contents'][0]
        self.assertEqual(data['caption_contents'][0]['type'], 'strong_emphasis')
        self.assertEqual(data['alt_text'], image.alt_text)
        self.assertEqual(result.highlights, highlight(source, spec='vfm'))
        self.assertIn('<strong>字</strong>', render_html(
            result.document, spec='vfm', full_document=False,
            vfm_options=VfmOptions(parse_figcaption_as_inline=True)))
        self.assertIn('data-source-line="1"', render_html(
            result.document, spec='vfm', full_document=False, line_numbers=True))
        for profile in ('commonmark', 'gfm', 'gfm-on-github'):
            other = parse_ast(source, spec=profile).contents[0].contents[0]
            self.assertIsNone(other.alt_text)
            with self.assertRaises(UnsupportedNodeError):
                render_html(result.document, spec=profile, unsupported='error',
                            full_document=False)
        self.assertEqual(output('![x](u)<!--comment-->'),
                         '<figure><img src="u" alt="x">'
                         '<figcaption aria-hidden="true">x</figcaption></figure>')

    def test_code_metadata_highlights(self):
        text = '~~~ js:file title="new" {#id .extra}\r\n<&\r\n~~~'
        result = analyze(text, spec='vfm', line_numbers=True)
        block = result.document.contents[0]
        self.assertIsInstance(block, CodeBlock)
        self.assertEqual((block.language, block.caption, block.text), ('js', 'new', '<&\n'))
        self.assertEqual(block.attributes, {'id': 'id', 'class': 'extra'})
        self.assertEqual(block.line, 1)
        spans = {tag: [text[s.start:s.end] for s in result.highlights if tag in s.tags]
                 for tag in ('code.language', 'code.caption', 'punctuation.attribute')}
        self.assertEqual(spans['code.language'], ['js'])
        self.assertEqual(spans['code.caption'], ['file', '"new"'])
        self.assertEqual(spans['punctuation.attribute'], ['{#id .extra}'])
        data = parse(text, spec='vfm')['contents'][0]
        self.assertEqual((data['language'], data['caption']), ('js', 'new'))
        session = HighlightSession(spec='vfm')
        self.assertEqual(session.highlight(text), result.highlights)
        updated = text.replace('js:file', 'text:caption')
        self.assertEqual(session.highlight(updated), highlight(updated, spec='vfm'))
        other = parse_ast(text).contents[0]
        self.assertIsNone(other.language)
        self.assertIsNone(other.caption)
        self.assertIn('&lt;&amp;</code>', output(text))

    def test_options_validation_and_metadata(self):
        opts = VfmOptions(table_cell='align-class', captionless_image_policy='figure',
                          assign_id_to_figcaption=True, parse_figcaption_as_inline=True,
                          img_figcaption_order='figcaption-img')
        source = ('---\nvfm: {table: {cell: invalid}, captionlessImagePolicy: 2, '
                  'assignIdToFigcaption: false, imgFigcaptionOrder: []}\n---\n'
                  '![**caption**](x){#id}\n\n![](x)\n\n| a |\n| :- |')
        html = output(source, vfm_options=opts)
        self.assertIn('<figcaption aria-hidden="true"><strong>caption</strong></figcaption>'
                      '<img src="x" alt="caption" id="id">', html)
        self.assertIn('<figure><img src="x"></figure>', html)
        self.assertIn('class="table-align-left"', html)
        for key in ('captionless_image_policy', 'img_figcaption_order', 'table_cell'):
            with self.assertRaises(ValueError):
                VfmOptions(**{key: 'invalid'})
            with self.assertRaises(TypeError):
                VfmOptions(**{key: False})
        for key in ('assign_id_to_figcaption', 'parse_figcaption_as_inline'):
            with self.assertRaises(TypeError):
                VfmOptions(**{key: 'true'})

    def test_safe_options_and_generated_style(self):
        source = ('---\nvfm: {allowUnsafeAttributes: true, allow_unsafe_attributes: true}\n'
                  '---\n~~~text:caption {onclick="evil()" style="color:red"}\na\n~~~\n\n'
                  '![caption](javascript:evil){style="color:red" onclick="evil()"}\n\n'
                  '| a |\n| -: |')
        options = VfmOptions(table_cell='align-style')
        safe = output(source, vfm_options=options)
        self.assertNotIn('onclick=', safe)
        self.assertNotIn('color:red', safe)
        self.assertIn('src=""', safe)
        self.assertIn('style="text-align: right"', safe)
        trusted = output(source, vfm_options=options, vfm_safety_options=VfmSafetyOptions(
            allow_unsafe_attributes=True))
        self.assertIn('onclick="evil()"', trusted)
        self.assertEqual(trusted.count('onclick='), 1)
        self.assertEqual(trusted.count('style="color:red"'), 2)
        self.assertIn('src=""', trusted)
        self.assertNotIn('javascript:', trusted)

    def test_cli_options(self):
        cmd = ('render', '--fragment', '--parse-spec', 'vfm', '--spec', 'vfm')
        result = invoke_raw(*cmd, '--parse-figcaption-as-inline', '--assign-id-to-figcaption',
                            '--img-figcaption-order', 'figcaption-img',
                            '--captionless-image-policy', 'figure', '--table-cell', 'align-style',
                            data=b'![**x**](img){#id}\n\n![](img)\n\n| a |\n| -: |')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'<figcaption aria-hidden="true" id="id"><strong>x</strong>', result.stdout)
        self.assertIn(b'<figure><img src="img"></figure>', result.stdout)
        self.assertIn(b'style="text-align: right"', result.stdout)
        self.assertNotEqual(invoke_raw('render', '--fragment', '--table-cell',
                                       'align-style', data=b'x').returncode, 0)
