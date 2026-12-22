"""JSON assertions used by the existing 655 official document tests.

The expected object is derived independently from dataclass fields and the
published schema. This verifies serialization, not a second Markdown parser.
"""
import json
from dataclasses import fields
from pathlib import Path

from mal_markdown import JsonSerializer, parse, parse_json

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / 'docs/json_schema.json').read_text(encoding='utf-8'))


def assert_json_matches_ast(test, value, node, category='block'):
    test.assertIs(type(value), dict)
    kind = node.type
    expected = {'type': kind}
    if kind == 'root':
        definition = SCHEMA
    else:
        definition = SCHEMA['$defs'][kind]
        allowed = SCHEMA['$defs'][category]['properties']['type'].get('enum')
        if allowed is not None:
            test.assertIn(kind, allowed)
        else:
            test.assertEqual(kind, category)
    for field in fields(node):
        if field.name == 'source':
            continue
        data = getattr(node, field.name)
        if field.name in ('footnotes', 'link_definitions', 'attributes', 'heading_attributes', 'standalone', 'reference') and not data:
            continue
        if data is not None:
            expected[field.name] = data
    test.assertEqual(set(value), set(expected))
    test.assertLessEqual(set(definition['required']), set(value))
    test.assertLessEqual(set(value), set(definition['properties']))
    for name, data in expected.items():
        if name in ('attributes', 'heading_attributes'):
            test.assertEqual(value[name], dict(data))
        elif name == 'alignments':
            test.assertEqual(value[name], list(data))
        elif name in ('contents', 'heading', 'footnotes', 'link_definitions', 'caption_contents'):
            test.assertIs(type(value[name]), list)
            test.assertEqual(len(value[name]), len(data))
            child_category = definition['properties'][name]['items']['$ref'].split('/')[-1]
            for actual, child in zip(value[name], data):
                assert_json_matches_ast(test, actual, child, child_category)
        else:
            test.assertIs(type(value[name]), type(data))
            test.assertEqual(value[name], data)


def assert_json_api(test, source, document, *, spec="commonmark"):
    serialized = JsonSerializer().to_dict(document)
    assert_json_matches_ast(test, serialized, document)
    test.assertEqual(parse(source, spec=spec), serialized)
    for indent in (None, 2):
        encoded = parse_json(source, indent=indent, spec=spec)
        test.assertEqual(json.loads(encoded), serialized)
        test.assertEqual(encoded, json.dumps(
            serialized, ensure_ascii=False, indent=indent,
            separators=(',', ':') if indent is None else None,
        ))
