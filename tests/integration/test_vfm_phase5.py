"""VFM footnote grammar, document-local placement, and pinned HTML contracts."""
import json
from io import StringIO
import re
import unittest
from urllib.parse import unquote

from mal_markdown import (
    HighlightSession, HtmlRenderer, JsonSerializer, UnsupportedNodeError, VfmOptions,
    VfmSafetyOverrides, analyze, highlight, parse, parse_ast, parse_blocks, parse_inlines,
    render, render_html,
)
from mal_markdown.nodes import (
    Document, FootnoteDefinition, FootnoteDefinitionPosition, FootnoteReference, InlineFootnote,
    Paragraph, Text,
)
from audits.vfm.compare import output_options
from tests.integration.test_cli import invoke_raw
from tests.integration.test_vfm_phase4 import HtmlEvents
from tests.integration.test_vfm_reference import FIXTURE

_BLOCKS = frozenset(('section', 'aside', 'hr', 'ol', 'ul', 'li', 'p', 'blockquote',
                     'figure', 'figcaption', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
                     'pre', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'))


def canonical(html):
    """Normalize only structural linefeeds, attr order, entity spelling, and
    URL encoding of a generated footnote fragment (e.g. #fn-%E6%B3%A8).
    Preserve note bodies, inline spacing, IDs and backlink targets.
    """
    events = HtmlEvents(html).events
    result = []
    for i, event in enumerate(events):
        if event[0] == 'text' and not event[2] and not event[1].strip():
            prev = events[i-1] if i else None
            nxt = events[i+1] if i+1 < len(events) else None
            before = prev is None or prev[0] in ('start', 'end') and prev[1] in _BLOCKS
            after = nxt is None or nxt[0] in ('start', 'end') and nxt[1] in _BLOCKS
            if before and after or ('\n' in event[1] and prev
                                    and prev[0] == 'end' and prev[1] in _BLOCKS):
                continue
        if event[0] == 'start':
            event = (*event[:2], tuple(
                (key, unquote(value) if key == 'href' and value and value.startswith('#fn-')
                 else value) for key, value in event[2]))
        result.append(event)
    return result


def output(source, **kwargs):
    return render(source, parse_spec='vfm', spec='vfm', **{'full_document': False, **kwargs})


class VfmPhase5Tests(unittest.TestCase):
    def test_pinned_reference_footnotes(self):
        cases = json.loads((FIXTURE / 'cases.json').read_text(encoding='utf-8'))
        expected = {r['id']: r['html'] for r in json.loads(
            (FIXTURE / 'expected.json').read_text(encoding='utf-8'))['results'] if 'html' in r}
        for case in cases:
            if case['group'] != 'footnote':
                continue
            with self.subTest(case=case['id']):
                html = output(case['markdown'], **output_options(case['options'], 'vfm'))
                self.assertEqual(canonical(html), canonical(expected[case['id']]))

    def test_ast_and_highlights(self):
        source = 'A[^資料]{.ref} B^[**注**]\r\n\r\n[^資料]: 本文\r\n'
        result = analyze(source, spec='vfm', line_numbers=True)
        doc = result.document
        self.assertEqual(result.highlights, highlight(source, spec='vfm'))
        self.assertEqual(doc, parse_ast(source, spec='vfm', line_numbers=True))
        ref, inline = doc.contents[0].contents[1::2]
        self.assertIsInstance(ref, FootnoteReference)
        self.assertEqual(ref.label, '資料')
        self.assertEqual(ref.attributes, {'class': 'ref'})
        self.assertEqual(ref.line, 1)
        self.assertIsInstance(inline, InlineFootnote)
        self.assertEqual(inline.contents[0].contents[0].text, '注')
        self.assertEqual(inline.line, 1)
        self.assertIsInstance(doc.contents[1], FootnoteDefinitionPosition)
        self.assertEqual(doc.contents[1].line, 3)
        self.assertEqual(doc.footnotes[0].line, 3)
        self.assertEqual(doc.footnotes[0].contents[0].contents[0].text, '本文')
        self.assertEqual(parse_blocks(source, spec='vfm').footnotes[0].label, '資料')
        tags = {tag: [source[s.start:s.end] for s in result.highlights if tag in s.tags]
                for tag in ('footnote.reference', 'footnote.definition', 'footnote.inline',
                            'punctuation.attribute', 'markup.strong')}
        self.assertEqual(tags['footnote.reference'], ['資料'])
        self.assertEqual(tags['footnote.definition'], ['資料'])
        self.assertEqual(tags['footnote.inline'], ['**', '注', '**'])
        self.assertEqual(tags['punctuation.attribute'], ['{.ref}'])
        self.assertEqual(tags['markup.strong'], ['注'])
        session = HighlightSession(spec='vfm')
        self.assertEqual(session.highlight(source), result.highlights)
        changed = source.replace('資料', '補足').replace('注', '注釈')
        self.assertEqual(session.highlight(changed), highlight(changed, spec='vfm'))
        out = StringIO()
        JsonSerializer().dump(doc, out)
        self.assertEqual(json.loads(out.getvalue()), parse(source, spec='vfm', line_numbers=True))
        self.assertIn('data-source-line="3"', render_html(
            doc, spec='vfm', full_document=False, line_numbers=True))

    def test_profile_isolation_and_rendering_same_ast(self):
        source = 'A[^x] ^[inline]\n\n[^x]: note'
        doc = parse_ast(source, spec='vfm')
        for spec in ('commonmark', 'gfm', 'gfm-on-github'):
            self.assertFalse(any(isinstance(n, InlineFootnote)
                                 for n in parse_inlines('x^[abc]', spec=spec)))
            with self.assertRaises(UnsupportedNodeError):
                render_html(doc, spec=spec, full_document=False, unsupported='error')
        self.assertEqual(parse_inlines('[^missing]', spec='gfm-on-github'), (Text('[^missing]'),))
        self.assertEqual(parse_inlines('[^missing]', spec='vfm'), (FootnoteReference('missing'),))
        for mode, tag in [('pandoc', 'doc-endnotes'), ('dpub', '<aside'), ('gcpm', '<span')]:
            renderer = HtmlRenderer(spec='vfm', vfm_options=VfmOptions(footnote=mode))
            value = renderer.render(doc, full_document=False)
            self.assertIn(tag, value)
            self.assertEqual(value, ''.join(renderer.iter_html(doc, full_document=False)))
            self.assertNotIn('fnref3', value)
        # Cross-render a GitHub AST (without definition-position metadata).
        github = parse_ast('x[^n]\n\n[^n]: note', spec='gfm-on-github')
        self.assertIn('<aside', render_html(github, spec='vfm', full_document=False,
                                           vfm_options=VfmOptions(footnote='dpub')))

    def test_options_and_safety(self):
        properties = {'mode': 'dpub', 'call': {'data-note': 'call', 'onclick': 'evil()',
                      'href': 'javascript:evil'}, 'body': {'class': 'custom', 'style': 'color:red'}}
        opts = VfmOptions(footnote=properties)
        properties['body']['class'] = 'changed'
        src = 'A[^n]\n\n[^n]: note'
        html = output(src, vfm_options=opts)
        self.assertIn('class="custom"', html)
        self.assertIn('data-note="call"', html)
        self.assertNotIn('onclick', html)
        self.assertNotIn('color:red', html)
        self.assertNotIn('javascript:', html)
        enabled = output(src, vfm_options=opts,
                         vfm_safety_overrides=VfmSafetyOverrides(allow_unsafe_attributes=True))
        self.assertIn('onclick="evil()"', enabled)
        self.assertIn('style="color:red"', enabled)
        self.assertNotIn('javascript:', enabled)
        url_enabled = output(src, vfm_options=opts,
                             vfm_safety_overrides=VfmSafetyOverrides(allow_unsafe_urls=True))
        self.assertIn('href="javascript:evil"', url_enabled)
        self.assertNotIn('onclick=', url_enabled)
        yaml = ('---\nvfm: {footnote: {mode: gcpm, body: {class: custom, '
                'onclick: evil(), style: color:red}}, allowUnsafeAttributes: true}\n---\n')
        safe = output(yaml + src, vfm_options=opts)
        self.assertIn('<span', safe)
        self.assertIn('class="custom"', safe)
        self.assertNotIn('onclick=', safe)
        self.assertNotIn('color:red', safe)
        invalid = output('---\nvfm: {footnote: {mode: invalid}}\n---\n' + src,
                         vfm_options=VfmOptions(footnote='gcpm'))
        self.assertIn('<span', invalid)
        for value in ('invalid', {'mode': 'dpub', 'call': lambda: None},
                      {'mode': 'gcpm', 'body': {'class': [['a']]}}, {'mode': 'dpub', 'body': []}):
            with self.assertRaises((ValueError, TypeError)):
                VfmOptions(footnote=value)
        with self.assertRaises(TypeError):
            VfmOptions(footnote=True)

    def test_cli(self):
        cmd = ('render', '--fragment', '--parse-spec', 'vfm', '--spec', 'vfm')
        result = invoke_raw(*cmd, '--footnote', 'dpub', data=b'A[^n]\n\n[^n]: note')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'<aside id="fn1"', result.stdout)
        self.assertNotEqual(invoke_raw('render', '--fragment', '--footnote', 'gcpm',
                                       data=b'x').returncode, 0)

    def test_unclosed_nested_and_reused_reference(self):
        for text in ('^[' * 10000, '[^' * 10000):
            self.assertEqual(parse_inlines(text, spec='vfm'), (Text(text),))
        nested = '^[' * 120 + 'end' + ']' * 120
        self.assertIsInstance(parse_inlines(nested, spec='vfm')[0], InlineFootnote)
        n = FootnoteReference('x')
        doc = Document((Paragraph((n, Text(' and '), n)),),
                       footnotes=(FootnoteDefinition(label='x',
                                                     contents=(Paragraph((Text('note'),)),)),))
        html = render_html(doc, spec='vfm', full_document=False)
        self.assertEqual(re.findall(r'id="fnref[^"]*"', html), ['id="fnref1"', 'id="fnref1-1"'])
        self.assertIn('role="doc-footnote"', output('[^1] then ^[note]',
                      vfm_options=VfmOptions(footnote='dpub')))
        link = output('[text[^n]](x)\n\n[^n]: note')
        self.assertIn('</a><a id="fnref1"', link)
