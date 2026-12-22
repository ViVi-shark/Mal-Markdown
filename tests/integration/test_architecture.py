"""Guard the semantic AST boundary across independent processing layers."""
import ast
import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path

import mal_markdown


class ArchitectureTests(unittest.TestCase):
    def run_isolated(self, program: str) -> None:
        env = os.environ.copy()
        env['PYTHONPATH'] = os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p)
        process = subprocess.run(
            [sys.executable, '-c', program], env=env,
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(process.returncode, 0, process.stderr)

    def test_ast_and_serializer_do_not_load_parser(self) -> None:
        self.run_isolated('''
import sys
from mal_markdown import Document, JsonSerializer
from mal_markdown.nodes import Paragraph, Text
ast = Document((Paragraph((Text('manual AST'),)),))
assert JsonSerializer().to_dict(ast) == {
    'type': 'root', 'contents': [{'type': 'paragraph', 'contents': [{'type': 'text', 'text': 'manual AST'}]}]
}
assert not any(n == 'mal_markdown.parser' or n.startswith('mal_markdown.parser.')
               for n in sys.modules)
''')

    def test_parser_does_not_load_serializers_or_cli(self) -> None:
        self.run_isolated('''
import sys
from mal_markdown.parser import parse_ast
from mal_markdown.nodes import Document
assert isinstance(parse_ast('# heading'), Document)
for forbidden in ('mal_markdown.serializers', 'mal_markdown.cli', 'mal_markdown.api',
                  'mal_markdown.renderers', 'jsongreipr'):
    assert not any(n == forbidden or n.startswith(forbidden + '.') for n in sys.modules)
''')

    def test_ast_renderer_is_independent(self) -> None:
        self.run_isolated('''
import sys
from mal_markdown import Document, HtmlRenderer, render, render_html
from mal_markdown.nodes import Paragraph, Text
doc = Document((Paragraph((Text('Hello'),)),))
assert render(doc, full_document=False) == render_html(doc, full_document=False)
assert HtmlRenderer().render(doc, full_document=True, title="Example").startswith('<!DOCTYPE html>')
for spec in ('gfm', 'gfm-on-github', 'vfm'):
    assert render_html(doc, spec=spec, full_document=False) == '<p>Hello</p>'
for name in ('mal_markdown.parser', 'mal_markdown.serializers', 'jsongreipr'):
    assert name not in sys.modules
''')

    def test_core_import_directions(self) -> None:
        # Check both relative and absolute static imports, including local imports.
        # Works on source and installed wheel. Shared rules cannot import either component.
        root = Path(mal_markdown.__file__).parent
        allowed = {
            'nodes': {'nodes'},
            'parser': {'parser', 'nodes', 'shared'},
            'shared': {'shared'},
            'serializers': {'serializers', 'nodes'},
            'renderers': {'renderers', 'nodes', 'shared'},
        }
        for layer, dependencies in allowed.items():
            for path in (root / layer).rglob('*.py'):
                module = 'mal_markdown.' + '.'.join(path.relative_to(root).with_suffix('').parts)
                package = module.rsplit('.', 1)[0]
                for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                    targets = []
                    if isinstance(node, ast.Import):
                        targets.extend(alias.name for alias in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        name = '.' * node.level + (node.module or '')
                        resolved = importlib.util.resolve_name(name, package)
                        if resolved == 'mal_markdown':
                            targets.extend(resolved + '.' + a.name for a in node.names)
                        else:
                            targets.append(resolved)
                    for target in targets:
                        if target == 'mal_markdown' or target.startswith('mal_markdown.'):
                            parts = target.split('.')
                            with self.subTest(path=path.name, target=target):
                                self.assertGreater(len(parts), 1)
                                self.assertIn(parts[1], dependencies)

    def test_public_import_compatibility(self) -> None:
        from mal_markdown import BlockParser, InlineParser, MarkdownParser, parse_ast
        from mal_markdown.blocks import RawList
        from mal_markdown.context import ParseContext
        from mal_markdown.source import SourceLine
        from mal_markdown.inlines import InlineParser as OldInlineParser
        from mal_markdown.parser import (
            BlockParser as NewBlockParser, MarkdownParser as NewMarkdownParser,
            parse_ast as new_parse_ast,
        )
        from mal_markdown.parser.blocks import RawList as NewRawList
        from mal_markdown.parser.context import ParseContext as NewParseContext
        from mal_markdown.parser.source import SourceLine as NewSourceLine

        for old, new in (
            (BlockParser, NewBlockParser), (InlineParser, OldInlineParser),
            (MarkdownParser, NewMarkdownParser), (parse_ast, new_parse_ast),
            (RawList, NewRawList), (ParseContext, NewParseContext),
            (SourceLine, NewSourceLine),
        ):
            self.assertIs(old, new)
        self.assertTrue(set(mal_markdown.__all__) <= set(dir(mal_markdown)))
