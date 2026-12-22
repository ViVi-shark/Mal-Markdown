"""VFM HTML boundaries and cross-feature compatibility with the pinned corpus."""
import unittest

from audits.vfm.compatibility import audit, canonical
from mal_markdown import VfmSafetyOverrides, parse_ast, render_html
from mal_markdown.nodes import HtmlBlock, Paragraph, Section


class VfmPhase7Tests(unittest.TestCase):
    def test_corpus(self):
        statuses = audit()
        self.assertEqual(len(statuses), 259)
        self.assertEqual({key: value for key, value in statuses.items()
                          if value not in ('equal', 'equivalent')}, {
            'metadata-duplicate': 'both-rejected', 'metadata-invalid': 'both-rejected',
            'mathml': 'unmapped-options',
            'phase6-heading': 'mathjax', 'phase6-full-no-script': 'mathjax',
            'phase6-raw-mathml': 'mathjax',
            'code-plain': 'prism', 'code-colon': 'prism', 'code-title': 'prism',
            'doc-code-caption': 'prism',
            'metadata-unclosed': 'different', 'metadata-trailing': 'different',
            'phase3-yaml-bigint': 'different', 'phase3-yaml-binary': 'different',
        })

    def test_comparison_preserves_content(self):
        for html in ('<pre>\n</pre>', '<code>\n</code>', '<script>\n</script>',
                     '<em>a</em>\n<b>b</b>', '<p>a\nb</p>', '<!--\n-->', '<span>\n</span>'):
            with self.subTest(html=html):
                self.assertNotEqual(canonical(html), canonical(html.replace('\n', '')))
        self.assertNotEqual(canonical('<!doctype html>'), canonical(''))

    def test_blank_line_restarts_markdown(self):
        for tag in ('div', 'textarea'):
            source = f'<{tag}>\n\n**bold**\n\n</{tag}>'
            doc = parse_ast(source, spec='vfm')
            self.assertEqual(list(map(type, doc.contents)), [HtmlBlock, Paragraph, HtmlBlock])
            self.assertEqual(render_html(doc, spec='vfm', full_document=False),
                             '<p><strong>bold</strong></p>')
        self.assertEqual(len(parse_ast(source, spec='commonmark').contents), 1)
        self.assertEqual(len(parse_ast('<div>\n**bold**\n</div>', spec='vfm').contents), 1)

    def test_section_extent(self):
        source = '<DIV title="a > b">\n\n# Hi\n\n<!-- <div> -->\n\n</div>\n\nAfter'
        doc = parse_ast(source, spec='vfm', line_numbers=True)
        self.assertEqual(list(map(type, doc.contents)), [HtmlBlock, Section, HtmlBlock, Paragraph])
        section = doc.contents[1]
        self.assertEqual(section.line, 3)
        self.assertLessEqual(section.source.end, source.index('</div>'))
        self.assertEqual(section.contents[0].text, '<!-- <div> -->\n')

    def test_pre_and_script_safety(self):
        source = '<pre title=">">\n\n*x*\n</pre>\n\n<script>1</script>'
        doc = parse_ast(source, spec='vfm')
        override = VfmSafetyOverrides(allow_unfiltered_raw_html=True)
        def output(**kwargs):
            return render_html(doc, spec='vfm', full_document=False, **kwargs)
        self.assertEqual(output(vfm_safety_overrides=override), '')
        self.assertIn('&lt;script>', output(allow_raw_html=True))
        trusted = output(allow_raw_html=True, vfm_safety_overrides=override)
        self.assertIn('<script>1</script>', trusted)
        self.assertIn('<pre title=">">\n*x*\n</pre>', trusted)
        self.assertIn('>\n\n*x*', doc.contents[0].text)
        self.assertIn('>\n\n*x*', render_html(doc, spec='commonmark', full_document=False,
                                               allow_raw_html=True))
