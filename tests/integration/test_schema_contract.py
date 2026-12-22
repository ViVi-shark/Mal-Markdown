"""Keep the draft JSON contract aligned with the semantic AST.

This checks the schema contract independently of the production serializer.
"""

import json
import unittest
from dataclasses import fields
from pathlib import Path

from mal_markdown import nodes

ROOT = Path(__file__).resolve().parents[2]


class SchemaContractTests(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads((ROOT / 'docs/json_schema.json').read_text(encoding='utf-8'))
        self.defs = self.schema['$defs']

    def test_document_envelope(self):
        self.assertEqual(self.schema['required'], ['type', 'contents'])
        self.assertEqual(set(self.schema['properties']), {
            'type', 'line', 'contents', 'footnotes', 'link_definitions', 'front_matter',
        })
        self.assertFalse(self.schema['additionalProperties'])

    def test_all_concrete_nodes_are_defined(self):
        concrete = {getattr(nodes, name).type: getattr(nodes, name)
                    for name in nodes.__all__
                    if isinstance(getattr(nodes, name), type)
                    and issubclass(getattr(nodes, name), nodes.Node)
                    and getattr(nodes, name).type is not None}
        self.assertIs(concrete.pop('root'), nodes.Document)
        self.assertEqual(self.schema['properties']['type']['const'], 'root')
        self.assertEqual(set(concrete), set(self.defs) - {'block', 'inline'})
        for kind, cls in concrete.items():
            with self.subTest(kind=kind):
                properties = self.defs[kind]['properties']
                self.assertEqual(properties['type']['const'], kind)
                self.assertEqual(set(properties) - {'type'}, {f.name for f in fields(cls)} - {'source'})
                self.assertFalse(self.defs[kind]['additionalProperties'])

    def test_categories(self):
        blocks = set(self.defs['block']['properties']['type']['enum'])
        inlines = set(self.defs['inline']['properties']['type']['enum'])
        special = {'list_item', 'table_row', 'table_cell', 'footnote_definition',
                   'link_definition', 'github_yaml_front_matter', 'vfm_yaml_front_matter'}
        self.assertFalse(special & (blocks | inlines))
        self.assertFalse(blocks & inlines)
        self.assertEqual(blocks | inlines | special, set(self.defs) - {'block', 'inline'})

    def test_disjoint_type_dispatch_matches_concrete_definitions(self):
        for kind in ('block', 'inline'):
            category = self.defs[kind]
            names = category['properties']['type']['enum']
            self.assertEqual(category['type'], 'object')
            self.assertEqual(category['required'], ['type'])
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(category['allOf'], [
                {'if': {'properties': {'type': {'const': name}}},
                 'then': {'$ref': f'#/$defs/{name}'}} for name in names])
            for name in names:
                self.assertIn('type', self.defs[name]['required'])
                self.assertEqual(self.defs[name]['properties']['type']['const'], name)

    def test_fixture_covers_every_node_type(self):
        fixture = json.loads((ROOT / 'tests/fixtures/ast_example.json').read_text(encoding='utf-8'))
        seen = set()
        def walk(node):
            if 'type' in node:
                seen.add(node['type'])
            if 'front_matter' in node:
                walk(node['front_matter'])
            for field in ('heading', 'contents', 'footnotes', 'link_definitions'):
                for child in node.get(field, []):
                    walk(child)
        walk(fixture)
        walk(json.loads((ROOT / 'tests/fixtures/ast_example_vfm.json').read_text(
            encoding='utf-8')))
        walk(json.loads((ROOT / 'tests/fixtures/ast_example_vfm_phase3.json').read_text(
            encoding='utf-8')))
        walk(json.loads((ROOT / 'tests/fixtures/ast_example_vfm_phase5.json').read_text(
            encoding='utf-8')))
        walk(json.loads((ROOT / 'tests/fixtures/ast_example_vfm_phase6.json').read_text(
            encoding='utf-8')))
        self.assertEqual(seen, {'root'} | set(self.defs) - {'block', 'inline'})
