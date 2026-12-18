import unittest

from mal_markdown.parser.common.references import ReferenceDefinition, ReferenceMap, normalize_label
from mal_markdown.parser.context import ParseContext


class ReferenceTests(unittest.TestCase):
    def test_unicode_casefold(self):
        self.assertEqual(normalize_label("ẞ"), normalize_label("SS"))
        self.assertEqual(normalize_label("日本語"), "日本語")

    def test_specified_whitespace_only(self):
        self.assertEqual(normalize_label(" \tFoo\r\n\tBAR  "), "foo bar")
        self.assertNotEqual(normalize_label("A\u00a0B"), normalize_label("A B"))
        self.assertNotEqual(normalize_label("A\fB"), normalize_label("A B"))

    def test_raw_label_not_decoded(self):
        self.assertNotEqual(normalize_label(r"a\!"), normalize_label("a!"))
        self.assertNotEqual(normalize_label("&amp;"), normalize_label("&"))

    def test_first_definition_wins(self):
        refs = ReferenceMap()
        first = ReferenceDefinition("/one", "")
        self.assertTrue(refs.register("  Foo\tBAR ", first))
        self.assertFalse(refs.register("foo bar", ReferenceDefinition("/two")))
        self.assertIs(refs.resolve("FOO BAR"), first)
        self.assertEqual(len(refs), 1)

    def test_empty_and_unknown(self):
        refs = ReferenceMap()
        self.assertFalse(refs.register(" \r\n\t", ReferenceDefinition("/")))
        self.assertIsNone(refs.resolve("missing"))
        self.assertEqual(len(refs), 0)

    def test_context_isolation(self):
        one, two = ParseContext(), ParseContext()
        one.references.register("x", ReferenceDefinition("/one"))
        self.assertIsNone(two.references.resolve("x"))

    def test_invalid_definition(self):
        with self.assertRaises(TypeError):
            ReferenceMap().register("x", "/")
        with self.assertRaises(TypeError):
            ReferenceDefinition(None)
