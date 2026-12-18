"""Historical dev8 audit: verify the dispatch rewrite against the dev7 schema.

Run with the dev8 snapshot; dev15 intentionally adds sections in draft 2.
"""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline', type=Path, help='dev7 project root')
    args = parser.parse_args()
    old = json.loads((args.baseline/'docs/json_schema.json').read_text())
    new = json.loads(Path('docs/json_schema.json').read_text())
    for category in ('block', 'inline'):
        refs = old['$defs'][category]['oneOf']
        names = [ref['$ref'].split('/')[-1] for ref in refs]
        assert len(names) == len(set(names))
        for name in names:
            definition = old['$defs'][name]
            assert definition['type'] == 'object'
            assert 'type' in definition['required']
            assert definition['properties']['type']['const'] == name
        old['$defs'][category] = {
            'type': 'object', 'required': ['type'],
            'properties': {'type': {'enum': names}},
            'allOf': [{'if': {'properties': {'type': {'const': name}}}, 'then': ref}
                      for name, ref in zip(names, refs)],
        }
    assert new == old, 'schema differs beyond the equivalent dispatch rewrite'
    print('PASS: disjoint required type constants; exact transformed schema equality; root and 17 node definitions unchanged.')


if __name__ == '__main__':
    main()
