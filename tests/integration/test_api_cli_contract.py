"""Unicode and context contracts, plus embedded CLI resource isolation."""
import io
import json
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

import mal_markdown as mm
from mal_markdown.cli import main
from mal_markdown.nodes import (
    CodeBlock, CodeSpan, Document, HtmlBlock, HtmlInline, Image, Link, Paragraph, Text,
)
from mal_markdown.parser.common.references import ReferenceDefinition
from mal_markdown.parser.context import ParseContext
from mal_markdown.parser.source import SourceReader


class UnicodeContractTests(unittest.TestCase):
    def test_every_parse_entry_rejects_surrogates(self):
        entries = (
            mm.parse, mm.parse_ast, mm.parse_json, mm.parse_blocks, mm.parse_inlines,
            mm.MarkdownParser().parse, mm.BlockParser().parse, mm.InlineParser().parse,
            SourceReader,
        )
        for entry in entries:
            for bad in ('\ud800', '\udbff', '\udc00', '\udfff', '\ud83d\ude00'):
                with self.subTest(entry=entry, bad=repr(bad)):
                    with self.assertRaisesRegex(ValueError, 'surrogate at index 1'):
                        entry('x' + bad + 'z')

    def test_all_semantic_string_fields_reject_surrogates(self):
        fields = (
            (Text, 'text'), (CodeSpan, 'text'), (HtmlInline, 'text'),
            (HtmlBlock, 'text'), (CodeBlock, 'text'), (CodeBlock, 'info'),
            (Link, 'destination'), (Link, 'title'),
            (Image, 'destination'), (Image, 'title'),
        )
        for node, field in fields:
            for bad in ('\ud800', '\udfff', '\ud83d\ude00'):
                kwargs = {field: 'x' + bad}
                if node is CodeBlock:
                    kwargs.setdefault('text', '')
                if node in (Link, Image):
                    kwargs.setdefault('destination', '')
                with self.subTest(node=node.__name__, field=field, bad=repr(bad)):
                    with self.assertRaisesRegex(ValueError, f'{field} contains a surrogate'):
                        node(**kwargs)

    def test_scalar_values_and_semantic_text_preservation(self):
        # NUL and CR are valid scalar values. Only source preprocessing normalizes them.
        value = '日本語😀\ud7ff\ue000\U0010ffff\x00\r\n\ufeff'
        inline = (Text(value), CodeSpan(value), HtmlInline(value),
                  Link(destination=value, title=value), Image(destination=value, title=value))
        ast = Document((Paragraph(inline), CodeBlock(value, info=value), HtmlBlock(value)))
        serializer = mm.JsonSerializer()
        result = serializer.to_dict(ast)
        self.assertEqual(json.loads(serializer.to_json(ast).encode('utf-8')), result)
        for item in result['contents'][0]['contents']:
            if 'text' in item:
                self.assertEqual(item['text'], value)
            else:
                self.assertEqual(item['destination'], value)
                self.assertEqual(item['title'], value)
        self.assertEqual(result['contents'][1]['info'], value)
        self.assertEqual(result['contents'][1]['text'], value)
        self.assertEqual(result['contents'][2]['text'], value)
        self.assertEqual(mm.parse('\ufeffa\x00\r\nb'), mm.parse('a\ufffd\nb'))
        scalar_text = '日本語😀\ud7ff\ue000\U0010ffff'
        self.assertEqual(mm.parse_ast(scalar_text), Document((Paragraph((Text(scalar_text),)),)))
        self.assertEqual(json.loads(mm.parse_json('日本語😀').encode('utf-8')),
                         mm.parse('日本語😀'))

    def test_reference_values_and_labels_follow_unicode_contract(self):
        for attrs in ({'destination': '\ud800'}, {'destination': '/u', 'title': '\udfff'}):
            with self.assertRaises(ValueError):
                ReferenceDefinition(**attrs)
        context = ParseContext()
        with self.assertRaises(ValueError):
            context.references.register('\ud800', ReferenceDefinition('/u'))
        with self.assertRaises(ValueError):
            context.references.resolve('\udfff')
        with self.assertRaises(ValueError):
            mm.parse_blocks('[r]: /u\n\n\ud800', context=context)
        self.assertEqual(len(context.references), 0)


class ContextContractTests(unittest.TestCase):
    def test_context_type_is_checked_before_parsing(self):
        for entry in (mm.parse_blocks, mm.parse_inlines,
                      mm.BlockParser().parse, mm.InlineParser().parse):
            for source in ('', 'plain', '[r]', '[r]: /u'):
                for context in (object(), False, 0, {}):
                    with self.subTest(entry=entry, source=source, context=context):
                        with self.assertRaisesRegex(TypeError, 'context must be a ParseContext'):
                            entry(source, context=context)

    def test_valid_context_can_still_be_shared(self):
        context = ParseContext()
        mm.parse_blocks('[r]: /u', context=context)
        self.assertEqual(mm.parse_inlines('[r]', context=context),
                         (Link(destination='/u', contents=(Text('r'),)),))
        self.assertEqual(mm.parse_inlines('[r]'), (Text('[r]'),))


@patch.dict('os.environ', TERM='xterm', NO_COLOR='', FORCE_COLOR='', PYTHON_COLORS='')
class EmbeddedCliTests(unittest.TestCase):
    def test_broken_stdout_does_not_touch_host_descriptor(self):
        for phase in ('write', 'flush'):
            for has_fd in (False, True):
                with self.subTest(phase=phase, has_fd=has_fd):
                    stream = unittest.mock.Mock()
                    if has_fd:
                        stream.fileno.return_value = 1
                    else:
                        stream.fileno.side_effect = io.UnsupportedOperation('fileno')
                    stream.buffer.write.side_effect = len
                    getattr(stream.buffer, phase).side_effect = BrokenPipeError(32, 'injected')
                    stderr = io.StringIO()
                    with patch('sys.stdout', stream), redirect_stderr(stderr), \
                         patch('mal_markdown.cli.parse._read_source', return_value='x'), \
                         patch('mal_markdown.cli.os.dup2') as duplicate:
                        self.assertEqual(main(['parse']), 1)
                    stream.fileno.assert_not_called()
                    duplicate.assert_not_called()
                    self.assertIn('injected', stderr.getvalue())

    def test_embedded_success_with_binary_stream_without_fd(self):
        stream = unittest.mock.Mock()
        stream.buffer = io.BytesIO()
        stream.fileno.side_effect = io.UnsupportedOperation('fileno')
        stderr = io.StringIO()
        with patch('sys.stdout', stream), redirect_stderr(stderr), \
             patch('mal_markdown.cli.parse._read_source', return_value='日本語'):
            self.assertEqual(main(['parse']), 0)
        self.assertEqual(stream.buffer.getvalue(), (mm.parse_json('日本語')+'\n').encode())
        self.assertEqual(stderr.getvalue(), '')
        stream.fileno.assert_not_called()
