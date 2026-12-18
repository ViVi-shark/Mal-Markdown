"""Check line numbering and detached definitions on the full example corpora."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from mal_markdown import parse, parse_ast
from mal_markdown.parser.source import SourceReader
from tests.integration.test_locations import walk, GITHUB
from tests.integration.test_gfm_on_github import SAMPLE


def main():
    schema = json.loads(Path('docs/json_schema.json').read_text(encoding='utf-8'))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    seen = set()

    def verify(source, spec):
        doc = parse_ast(source, spec=spec, line_numbers=True)
        result = parse(source, spec=spec, line_numbers=True)
        validator.validate(result)
        raw = SourceReader(source).text
        end = max(1, raw.count('\n') + int(not raw.endswith('\n')))
        pending = [result]
        for node in walk(doc):
            data = pending.pop()
            seen.add(node.type)
            assert data['type'] == node.type
            assert data.pop('line') == node.line and 1 <= node.line <= end, node
            if node.source:
                assert node.line == 1 + raw.count('\n', 0, node.source.start), node
            for key in ('link_definitions', 'footnotes', 'contents', 'heading'):
                pending.extend(reversed(data.get(key, [])))
        assert not pending
        assert result == parse(source, spec=spec)

    for profile, fixtures in [('commonmark','commonmark'), ('gfm','gfm'), (GITHUB,'gfm')]:
        path = next(Path('tests/fixtures', fixtures).glob('spec-*.json'))
        cases = json.loads(path.read_text(encoding='utf-8'))
        for case in cases:
            verify(case['markdown'], profile)
        print(profile, len(cases), 'line presence, bounds, offsets, schema and projection OK')
    verify(SAMPLE, GITHUB)
    assert seen == {'root'} | (set(schema['$defs']) - {'inline','block'}), seen
    print('Node types covered:',len(seen))
    root = {'type':'root','contents':[]}
    note = {'type':'footnote_definition','label':'n','contents':[]}
    link = {'type':'link_definition','label':'l','destination':'/u'}
    for bad in [{'contents':[]}, root | {'type':'paragraph'}, root | {'line': False},
                root | {'line':0}, root | {'contents':[note]}, root | {'contents':[link]},
                root | {'footnotes':[link]}, root | {'link_definitions':[note]},
                root | {'contents':[{'type':'paragraph','contents':[],'line':-1}]}]:
        assert not validator.is_valid(bad), bad
    print('Negative schema controls OK')


if __name__ == '__main__':
    main()
