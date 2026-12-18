"""Check extended JSON, all known emoji names and mixed-syntax resilience."""
import json
from pathlib import Path
from random import Random

from jsonschema import Draft202012Validator
from mal_markdown import parse, parse_json, parse_inlines
from mal_markdown.nodes import Emoji
from mal_markdown.parser.gfm_on_github.emoji_names import NAMES
from tests.integration.test_gfm_on_github import SAMPLE, SPEC


def main():
    schema = json.loads(Path('docs/json_schema.json').read_text(encoding='utf-8'))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    validator.validate(json.loads(Path('tests/fixtures/ast_example.json').read_text(encoding='utf-8')))
    validator.validate(parse(SAMPLE, spec=SPEC))
    for name in sorted(NAMES):
        assert parse_inlines(f':{name}:', spec=SPEC) == (Emoji(name),)
    print('Verified emoji names:', len(NAMES))
    for node in [{'type': 'alert', 'kind': 'info', 'contents': []},
                 {'type': 'math_block', 'text': []},
                 {'type': 'footnote_definition', 'label': '', 'contents': []}]:
        key = 'footnotes' if node['type'] == 'footnote_definition' else 'contents'
        assert not validator.is_valid({'type': 'root', 'contents': [], key: [node]})
    for node in [{'type': 'footnote_reference'}, {'type': 'emoji', 'name': ''},
                 {'type': 'inline_math', 'text': None}]:
        assert not validator.is_valid({'type': 'root', 'contents': [{'type': 'paragraph', 'contents': [node]}]})
    print('AST fixture and extension schema checks passed')
    rng = Random(1740)
    parts = ['# title', '> ', '> [!NOTE]', '\n', '\n\n', '- ', '- [x] ', '    ', '\t',
             '[^1]: ', '[^1]', '\n[^2]:', '[^a]: ', '```math', '```', '$$', '$$x$$', '$',
             '\\$', ':smile:', '~a~', '*a*', 'x|y\n-|-\n', 'foo', '[a](/x)', '<i>',
             '> [!TIP]\n> ', '    # title', '   \n']
    for i in range(6000):
        source = ''.join(rng.choices(parts, k=rng.randint(1, 48)))
        result = json.loads(parse_json(source, spec=SPEC))
        if i % 20 == 0:
            validator.validate(result)
    print('6000 mixed inputs parsed and decoded, 300 validated against the schema, seed 1740')


if __name__ == '__main__':
    main()
