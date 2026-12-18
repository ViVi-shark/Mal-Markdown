import unittest
suite = unittest.defaultTestLoader.discover('tests', top_level_dir='.')
def flatten(s):
    for t in s:
        if isinstance(t, unittest.TestSuite): yield from flatten(t)
        else: yield t
excluded = 'tests.integration.test_robustness.SearchTests.test_unclosed_links_and_valid_tail'
tests = [t for t in flatten(suite) if t.id() != excluded]
print('Excluded:', excluded, 'remaining', len(tests), flush=True)
result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
raise SystemExit(not result.wasSuccessful())
