"""GitHub site extensions, with fresh reference state for every rendering."""
from collections.abc import Mapping

from ...nodes.front_matter import YamlValue
from ...nodes import (
    Alert, Document, Emoji, FootnoteDefinition, FootnoteReference, InlineMath, InlineNode,
    Link, MathBlock, Node, GitHubYamlFrontMatter,
)
from ...nodes.base import require_string
from ..commonmark.html import Parts
from ..commonmark.support import Capabilities
from ..commonmark.text import escaped
from ..gfm import GfmOutput
from .math import MathRenderer


def _emoji(name: str) -> str:
    from .emoji_data import EMOJI

    return EMOJI.get(name, f':{name}:')


class GitHubOutput(GfmOutput):
    capabilities = Capabilities(
        containers=GfmOutput.capabilities.containers + (Alert, FootnoteDefinition),
        leaves=GfmOutput.capabilities.leaves + (
            Emoji, FootnoteReference, InlineMath, MathBlock, GitHubYamlFrontMatter,
        ),
        tasks=True,
    )

    def __init__(self, *, pretty: bool, line_numbers: bool, allow_raw_html: bool,
                 math_renderer: MathRenderer) -> None:
        super().__init__(pretty=pretty, line_numbers=line_numbers, allow_raw_html=allow_raw_html)
        self.math_renderer = math_renderer
        self.definitions: dict[str, FootnoteDefinition] = {}
        self.numbers: dict[str, int] = {}
        self.notes: list[FootnoteDefinition] = []
        self.link_notes: list[str] | None = None

    @staticmethod
    def extra_text(node: InlineNode) -> str | tuple[InlineNode, ...]:
        if isinstance(node, InlineMath):
            return node.text
        if isinstance(node, Emoji):
            return _emoji(node.name)
        return GfmOutput.extra_text(node)

    def math(self, node: InlineMath | MathBlock) -> str:
        html = self.math_renderer(node.text, display=isinstance(node, MathBlock),
                                  line=node.line if self.line_numbers else None)
        require_string(html, 'math_renderer result')
        return html

    def reference(self, node: FootnoteReference) -> str:
        key = node.label.casefold()
        definition = self.definitions.get(key)
        if definition is None:
            return escaped(f'[^{node.label}]')
        number = self.numbers.get(key)
        if number is None:
            self.notes.append(definition)
            number = self.numbers[key] = len(self.notes)
        attr = self.location(node)
        return f'<sup{attr}><a href="#fn-{number}"{attr}>{number}</a></sup>'

    def metadata(self, value: YamlValue, depth: int, attr: str = '') -> Parts:
        """Mappings use one row per key. Sequences occupy a single nested row."""
        if not isinstance(value, (Mapping, tuple)):
            if isinstance(value, bool):
                yield 'true' if value else 'false'
            elif value is not None:
                yield escaped(str(value))
            return
        if not value:
            return
        pad, row = self.indent(depth), self.indent(depth + 2)
        cell = self.indent(depth + 3)
        group = self.indent(depth + 1)
        yield f'<table{attr}>{self.nl}{group}<tbody>{self.nl}'
        if isinstance(value, Mapping):
            for key, child in value.items():
                yield f'{row}<tr>{self.nl}{cell}<th>{escaped(key)}</th>{self.nl}{cell}<td>'
                yield from self.metadata(child, depth + 3)
                yield f'</td>{self.nl}{row}</tr>{self.nl}'
        else:
            yield f'{row}<tr>{self.nl}'
            for child in value:
                yield f'{cell}<td>'
                yield from self.metadata(child, depth + 3)
                yield f'</td>{self.nl}'
            yield f'{row}</tr>{self.nl}'
        yield f'{group}</tbody>{self.nl}{pad}</table>'

    def body(self, document: Document, depth: int) -> Parts:
        metadata = document.front_matter
        if isinstance(metadata, GitHubYamlFrontMatter) and metadata.data:
            yield self.indent(depth)
            yield from self.metadata(metadata.data, depth, self.location(metadata))
            yield self.nl
        for definition in document.footnotes:
            self.definitions.setdefault(definition.label.casefold(), definition)
        yield from super().body(document, depth)
        if not self.notes:
            return
        pad = self.indent(depth)
        inner = self.indent(depth + 1)
        item = self.indent(depth + 2)
        yield f'{pad}<section class="footnotes">{self.nl}'
        yield f'{inner}<ol>{self.nl}'
        # Notes may introduce other notes. Each label is enqueued only once.
        for number, note in enumerate(self.notes, 1):
            yield f'{item}<li id="fn-{number}"{self.location(note)}>{self.nl}'
            for block in note.contents:
                yield block, depth + 3
            yield f'{item}</li>{self.nl}'
        yield f'{inner}</ol>{self.nl}'
        yield f'{pad}</section>{self.nl}'

    def expand(self, node: Node, depth: int) -> Parts:
        if isinstance(node, MathBlock):
            yield self.indent(depth) + self.math(node) + self.nl
        elif isinstance(node, Alert):
            pad = self.indent(depth)
            yield f'{pad}<aside class="alert alert-{node.kind}"{self.location(node)}>{self.nl}'
            for block in node.contents:
                yield block, depth + 1
            yield f'{pad}</aside>{self.nl}'
        else:
            yield from super().expand(node, depth)

    def inline(self, node: InlineNode) -> Parts:
        if isinstance(node, InlineMath):
            yield self.math(node)
        elif isinstance(node, Link) and self.link_notes is None:
            # Footnote links in a link label must not produce nested anchors.
            self.link_notes = []
            yield from super().inline(node)
            yield from self.link_notes
            self.link_notes = None
        elif isinstance(node, FootnoteReference):
            reference = self.reference(node)
            if self.link_notes is None or node.label.casefold() not in self.definitions:
                yield reference
            else:
                self.link_notes.append(reference)
        elif isinstance(node, Emoji):
            yield escaped(_emoji(node.name))
        else:
            yield from super().inline(node)
