"""Compare encoding (excluding parsing/dictionary conversion) on identical data."""
import argparse
import json
import statistics
import sys
import time
from importlib.metadata import version
from pathlib import Path

import jsongreipr
from mal_markdown import parse


def measure(encoder, data, indent):
    options = dict(ensure_ascii=False, indent=indent,
                   separators=(',', ':') if indent is None else None)
    samples = []
    try:
        for _ in range(3):
            start = time.perf_counter()
            output = encoder(data, **options)
            samples.append(time.perf_counter() - start)
        return output, dict(seconds=statistics.median(samples), samples=samples,
                            chars=len(output))
    except RecursionError:
        return None, dict(error='RecursionError')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('encoder-results.json'))
    args = parser.parse_args()
    unit = '# Heading\n\n日本語 **bold** with [link](/u "title"), `code`.\n\n- first\n- second\n\n'
    sources = {'technical-512': unit * 512, 'plain-1MiB': 'x' * 1048576,
               'quote-5000': '> ' * 5000 + 'x'}
    rows = []
    for name, source in sources.items():
        data = parse(source)
        for indent in ((None,) if name == 'quote-5000' else (None, 2)):
            old, before = measure(json.dumps, data, indent)
            new, after = measure(jsongreipr.dumps, data, indent)
            assert new is not None
            if old is not None:
                assert old == new
            rows.append(dict(case=name, indent=indent, stdlib=before, jsongreipr=after))
    results = dict(python=sys.version, jsongreipr=version('jsongreipr'), rows=rows)
    args.output.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
