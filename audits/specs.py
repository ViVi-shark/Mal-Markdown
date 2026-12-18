"""Check the two published corpora, output differences and JSON Schema."""
from pathlib import Path
import json
import sys
import importlib.metadata

from jsonschema import Draft202012Validator
from mal_markdown import parse, parse_ast, parse_json
from tests.conformance.html_oracle import project_html
from tests.conformance.test_gfm import FILTERED_BLOCKS, EXTENDED_LINKS, combined_html


def main():
    print('Python', sys.version.split()[0], sys.platform)
    print('Jsongreipr', importlib.metadata.version('jsongreipr'))
    schema = json.loads(Path('docs/json_schema.json').read_text(encoding='utf-8'))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    for spec, version, count in [('commonmark', '0.31.2', 655), ('gfm', '0.29-gfm', 677)]:
        path = Path('tests/fixtures') / spec / f'spec-{version}.json'
        cases = json.loads(path.read_text(encoding='utf-8'))
        assert [case['example'] for case in cases] == list(range(1, count + 1))
        differences = set()
        for case in cases:
            source = case['markdown']
            value = parse(source, spec=spec)
            validator.validate(value)
            html = project_html(parse_ast(source, spec=spec))
            if html != case['html']:
                differences.add(case['example'])
            if spec == 'gfm':
                assert html == combined_html(case), case['example']
            else:
                assert parse_json(source) == parse_json(source, spec=spec)
        print(spec, 'schema', len(cases), 'exact published HTML', len(cases)-len(differences),
              'extension differences', sorted(differences))
        if spec == 'gfm':
            assert differences == FILTERED_BLOCKS | set(EXTENDED_LINKS)
        else:
            assert not differences
    for source in ('<script>x</script>', 'x <title>', '- [x] done', 'A|B\n-|-\na|b'):
        validator.validate(parse(source, spec='gfm'))
    for bad in [
        {'type': 'table', 'alignments': [], 'contents': []},
        {'type': 'table_cell', 'contents': []},
        {'type': 'html_block', 'text': 'x', 'tagfilter': False},
        {'type': 'list', 'tight': True, 'ordered': False, 'contents': [
            {'type': 'list_item', 'checked': 1, 'contents': []}]},
    ]:
        assert not validator.is_valid({'type': 'root', 'contents': [bad]})
    print('Additional schema controls passed')


if __name__ == '__main__':
    main()
