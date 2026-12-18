"""Input and metadata contracts not observable in the official HTML examples."""

import unittest

from mal_markdown.parser.source import LineScanner, SourceReader


class SourceReaderTests(unittest.TestCase):
    def test_normalization_and_physical_line_offsets(self):
        reader = SourceReader('\ufeffa\r\nb\rc\x00\n\ufeffd\u2028e\x0bf')
        self.assertEqual(reader.text, 'a\nb\nc\ufffd\n\ufeffd\u2028e\x0bf')
        lines = list(reader)
        self.assertEqual([(l.text, l.start, l.end, l.number, l.has_ending) for l in lines], [
            ('a', 0, 2, 1, True), ('b', 2, 4, 2, True), ('c\ufffd', 4, 7, 3, True),
            ('\ufeffd\u2028e\x0bf', 7, 13, 4, False),
        ])

    def test_no_synthetic_physical_line(self):
        self.assertEqual(list(SourceReader('')), [])
        lines = list(SourceReader('\n'))
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].has_ending)
        self.assertEqual(lines[0].text, '')

    def test_non_string_rejected(self):
        with self.assertRaises(TypeError):
            SourceReader(b'x')


class LineScannerTests(unittest.TestCase):
    def test_partial_tab_column_and_preservation(self):
        # The official tabs cases cover tab stops and literal tabs, but do not
        # expose the scanner's column / character-index distinction directly.
        line = next(iter(SourceReader(' \t\tfoo\tbar')))
        scanner = LineScanner(line)
        self.assertEqual(scanner.indent, 8)
        self.assertEqual(scanner.first_nonspace, 3)
        self.assertEqual(scanner.content, 'foo\tbar')
        self.assertEqual(scanner.strip_indent(2), '  \tfoo\tbar')
        self.assertEqual(scanner.strip_indent(5), '   foo\tbar')
        self.assertEqual(scanner.strip_indent(20), 'foo\tbar')
        self.assertEqual(scanner.strip_indent(0), line.text)
