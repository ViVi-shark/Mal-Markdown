"""Offline integrity checks for the Phase 0 VFM corpus, not VFM implementation tests."""
import json
import unittest
from pathlib import Path


FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures' / 'vfm'


class VfmReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((FIXTURE / 'cases.json').read_text(encoding='utf-8'))
        cls.reference = json.loads((FIXTURE / 'expected.json').read_text(encoding='utf-8'))

    def test_cases_and_reference_are_one_to_one(self):
        self.assertEqual(self.reference['version'], '2.7.2')
        ids = [case['id'] for case in self.cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [result['id'] for result in self.reference['results']])
        for case, result in zip(self.cases, self.reference['results'], strict=True):
            with self.subTest(case=case['id']):
                self.assertIsInstance(case['markdown'], str)
                self.assertIsInstance(case['options'], dict)
                if 'expected_error' in case:
                    self.assertEqual(result['error']['name'], case['expected_error'])
                    self.assertNotIn('html', result)
                else:
                    self.assertIsInstance(result['html'], str)
                    self.assertIsInstance(result['metadata'], dict)
                    self.assertNotIn('error', result)
                if 'upstream_html' in case:
                    self.assertEqual(result['html'], case['upstream_html'])
                    self.assertIn('upstream', case)

    def test_reference_covers_major_syntax_groups(self):
        self.assertEqual({case['group'] for case in self.cases}, {
            'attribute', 'base', 'break', 'code', 'figure', 'footnote',
            'html', 'link', 'math', 'metadata', 'ruby', 'section', 'table', 'toc',
        })


if __name__ == '__main__':
    unittest.main()
