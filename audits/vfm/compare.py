"""Compare current Mal-Markdown profiles with VFM reference HTML.

The comparison is exact, including whitespace, attributes and page wrappers.
VFM-specific options not yet implemented in Mal-Markdown: report these
separately, never count them as matched against a different configuration.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from mal_markdown import parse, render

ROOT = Path(__file__).resolve().parents[2] / 'tests' / 'fixtures' / 'vfm'
PROFILES = ('commonmark', 'gfm', 'gfm-on-github', 'vfm')


def compare(spec):
    cases = json.loads((ROOT / 'cases.json').read_text(encoding='utf-8'))
    reference = json.loads((ROOT / 'expected.json').read_text(encoding='utf-8'))
    results = {item['id']: item for item in reference['results']}
    rows = []
    for case in cases:
        row = {'id': case['id'], 'group': case['group']}
        options = case['options']
        original = results[case['id']]
        # Always record AST shape, even when rendering options cannot be mapped.
        doc = parse(case['markdown'], spec=spec)
        row['types'] = [node['type'] for node in doc['contents']]
        row['front_matter'] = 'front_matter' in doc
        if 'error' in original:
            row['status'] = 'reference-error'
        elif set(options) - {'partial'}:
            row['status'] = 'unmapped-options'
        else:
            try:
                actual = render(case['markdown'], parse_spec=spec, spec=spec,
                                full_document=not options.get('partial', True),
                                allow_raw_html=True)
            except ValueError as exc:
                row['status'] = 'render-error'
                row['error'] = str(exc)
            else:
                row['status'] = 'equal' if actual == original['html'] else 'different'
                if row['status'] == 'different':
                    row['actual'] = actual
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--spec', choices=PROFILES, action='append')
    parser.add_argument('--json', action='store_true', help='Include per-case differences')
    args = parser.parse_args()
    results = {spec: compare(spec) for spec in args.spec or PROFILES}
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for spec, rows in results.items():
            print(spec, dict(sorted(Counter(row['status'] for row in rows).items())))
            for row in rows:
                if row['status'] not in ('equal', 'unmapped-options'):
                    print(' ', row['id'], row['status'])


if __name__ == '__main__':
    main()
