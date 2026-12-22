"""Serialize the semantic AST using the Mal Markdown JSON schema."""

import jsongreipr
from typing import Protocol, TypeAlias
from collections.abc import Iterator, Mapping

from ..nodes.front_matter import YamlValue
from ..nodes import (
    Alert, Emoji, FootnoteDefinition, FootnoteDefinitionPosition, FootnoteReference,
    DisplayMath, InlineFootnote, InlineMath, MathBlock, Ruby, Shortcode,
    BlockQuote, CodeBlock, CodeSpan, Document, Emphasis, HardBreak, Heading, LinkDefinition,
    HtmlBlock, HtmlInline, Image, Link, ListBlock, ListItem, Node, Paragraph, Section,
    SoftBreak, Strikethrough, StrongEmphasis, Table, TableCell, TableRow, Text, ThematicBreak,
    VfmYamlFrontMatter,
)

JsonValue: TypeAlias = 'str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]'
JsonObject: TypeAlias = dict[str, JsonValue]


def _metadata(value: YamlValue) -> JsonValue:
    if isinstance(value, Mapping):
        return {key: _metadata(child) for key, child in value.items()}
    if isinstance(value, tuple):
        return [_metadata(child) for child in value]
    return value


class TextWriter(Protocol):
    """A synchronous text sink that accepts a complete fragment or raises."""

    def write(self, text: str, /) -> object: ...


def _validate_indent(indent: int | None) -> None:
    if indent is not None:
        if type(indent) is not int:
            raise TypeError('indent must be an integer or None')
        if indent < 0:
            raise ValueError('indent must be nonnegative')


class JsonSerializer:
    """Convert a Document to fresh JSON-compatible objects, a JSON string or a text stream.

    Only schema fields are emitted. Source offsets are omitted;
    optional attributes with value None are absent, not null.
    """

    def to_dict(self, document: Document) -> JsonObject:
        """Return a fresh dictionary, with child sequences represented as lists."""
        if not isinstance(document, Document):
            raise TypeError('document must be a Document')
        root: JsonObject = {'type': document.type}
        if document.line is not None:
            root['line'] = document.line
        if document.front_matter is not None:
            metadata = document.front_matter
            fields: JsonObject = {'type': metadata.type, 'text': metadata.text,
                                  'data': _metadata(metadata.data)}
            if metadata.line is not None:
                fields['line'] = metadata.line
            if isinstance(metadata, VfmYamlFrontMatter):
                fields['non_finite'] = dict(metadata.non_finite)
            root['front_matter'] = fields
        stack: list[tuple[Iterator[Node], list[JsonValue]]] = []
        for name, nodes in (('contents', document.contents),
                            ('footnotes', document.footnotes),
                            ('link_definitions', document.link_definitions)):
            if nodes or name == 'contents':
                array: list[JsonValue] = []
                root[name] = array
                stack.append((iter(nodes), array))
        while stack:
            children, output = stack[-1]
            node = next(children, None)
            if node is None:
                stack.pop()
                continue
            result = self._node_fields(node)
            output.append(result)
            if isinstance(node, Section):
                heading: list[JsonValue] = []
                body: list[JsonValue] = []
                result['heading'] = heading
                result['contents'] = body
                stack.append((iter(node.contents), body))
                stack.append((iter(node.heading), heading))
            elif isinstance(node, (Heading, ListBlock, Link, Image, Paragraph,
                                   BlockQuote, ListItem, Emphasis, StrongEmphasis,
                                   Strikethrough, Table, TableRow, TableCell,
                                   Alert, FootnoteDefinition, Ruby, InlineFootnote)):
                nested: list[JsonValue] = []
                result['contents'] = nested
                stack.append((iter(node.contents), nested))
                if isinstance(node, Image) and node.caption_contents is not None:
                    caption: list[JsonValue] = []
                    result['caption_contents'] = caption
                    stack.append((iter(node.caption_contents), caption))
        return root

    def to_json(self, document: Document, *, indent: int | None = None) -> str:
        """Return Unicode JSON without a trailing newline.

        None produces compact JSON; a nonnegative integer enables indentation.
        """
        _validate_indent(indent)
        return jsongreipr.dumps(
            self.to_dict(document), ensure_ascii=False, indent=indent,
            separators=(',', ':') if indent is None else None,
        )

    def dump(
        self, document: Document, fp: TextWriter, *, indent: int | None = None,
    ) -> None:
        """Write JSON fragments without building the complete encoded string.

        The full AST and JSON-compatible dictionary are still held in memory.
        The caller owns fp: this method neither flushes nor closes it, adds no
        trailing newline, and propagates errors (possibly after partial output).
        The text sink must accept each complete fragment or raise.
        """
        _validate_indent(indent)
        if not callable(getattr(fp, 'write', None)):
            raise TypeError('fp must be a text writer')
        jsongreipr.dump(
            self.to_dict(document), fp, ensure_ascii=False, indent=indent,
            separators=(',', ':') if indent is None else None,
        )

    def _node_fields(self, node: Node) -> JsonObject:
        # Explicit allowlist: adding an AST class requires updating the schema
        # and this serializer, rather than silently leaking internal fields.
        if type(node) not in (
            ThematicBreak, HardBreak, SoftBreak, Text, CodeSpan, HtmlInline,
            HtmlBlock, CodeBlock, Heading, ListBlock, Link, Image, LinkDefinition,
            Paragraph, BlockQuote, ListItem, Emphasis, StrongEmphasis, Section,
            Strikethrough, Table, TableRow, TableCell,
            Alert, Emoji, FootnoteDefinition, FootnoteDefinitionPosition, FootnoteReference,
            DisplayMath, InlineFootnote, InlineMath, MathBlock, Ruby, Shortcode,
        ) or node.type is None:
            raise TypeError(f'unsupported AST node: {type(node).__name__}')
        result: JsonObject = {'type': node.type}
        if node.line is not None:
            result['line'] = node.line
        for name in ('attributes', 'heading_attributes'):
            if (attributes := getattr(node, name, None)):
                result[name] = dict(attributes)
        if isinstance(node, Heading) and node.standalone:
            result['standalone'] = True
        if isinstance(node, Ruby):
            result['reading'] = node.reading
            return result
        if isinstance(node, LinkDefinition):
            result['label'] = node.label
            result['destination'] = node.destination
            if node.title is not None:
                result['title'] = node.title
            return result
        if isinstance(node, (ThematicBreak, HardBreak, SoftBreak)):
            return result
        if isinstance(node, Emoji):
            result['name'] = node.name
            return result
        if isinstance(node, (FootnoteReference, FootnoteDefinition, FootnoteDefinitionPosition)):
            result['label'] = node.label
            return result
        if isinstance(node, Shortcode):
            result['identifier'] = node.identifier
            result['arguments'] = node.arguments
            return result
        if isinstance(node, Alert):
            result['kind'] = node.kind
            return result
        if isinstance(node, (Text, CodeSpan, HtmlInline, HtmlBlock, CodeBlock,
                             InlineMath, DisplayMath, MathBlock)):
            result['text'] = node.text
            if isinstance(node, (HtmlBlock, HtmlInline)) and node.tagfilter is not None:
                result['tagfilter'] = node.tagfilter
            if isinstance(node, CodeBlock):
                for key in ('info', 'language', 'caption'):
                    if (value := getattr(node, key)) is not None:
                        result[key] = value
            return result
        if isinstance(node, (Heading, Section)):
            result['level'] = node.level
        elif isinstance(node, Table):
            result['alignments'] = list(node.alignments)
        elif isinstance(node, ListItem) and node.checked is not None:
            result['checked'] = node.checked
        elif isinstance(node, ListBlock):
            result['ordered'] = node.ordered
            result['tight'] = node.tight
            if node.start is not None:
                result['start'] = node.start
        elif isinstance(node, (Link, Image)):
            result['destination'] = node.destination
            if node.title is not None:
                result['title'] = node.title
            if isinstance(node, Image):
                if node.alt_text is not None:
                    result['alt_text'] = node.alt_text
                if node.reference:
                    result['reference'] = True
        if isinstance(node, (Heading, Section, ListBlock, Link, Image, Paragraph,
                             BlockQuote, ListItem, Emphasis, StrongEmphasis,
                             Strikethrough, Table, TableRow, TableCell, InlineFootnote)):
            return result
        raise AssertionError('unhandled known AST node')
