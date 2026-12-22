"""Open container frames and list tightness bookkeeping."""
from dataclasses import dataclass, field, replace
from typing import Literal

from ...context import ParseContext
from ...spec import MarkdownSpec
from ....nodes import FootnoteDefinitionPosition, SourceSpan
from .model import RawAlert, RawBlock, RawBlockQuote, RawFootnoteDefinition, RawList, RawListItem


@dataclass(slots=True)
class ContainerFrame:
    kind: Literal['root', 'quote', 'list', 'item', 'footnote']
    start: int
    end: int
    children: list[RawBlock] = field(default_factory=list)
    items: list[RawListItem] = field(default_factory=list)
    width: int = 0
    delimiter: str = ''
    number: int | None = None
    has_child: bool = False
    pending_blank: bool = False
    loose: bool = False
    checked: bool | None = None
    label: str = ''
    alert: str | None = None

    def start_child(self) -> None:
        if self.has_child and self.pending_blank:
            self.loose = True
        self.has_child = True
        self.pending_blank = False

    def positioned(self, context: ParseContext) -> tuple[RawBlock, ...]:
        if not context.line_numbers:
            return tuple(self.children)
        result: list[RawBlock] = []
        for child in self.children:
            assert child.source is not None
            result.append(replace(child, line=context.line_at(child.source.start)))
        return tuple(result)

    def finish(self, parent: 'ContainerFrame', context: ParseContext,
               notes: list[RawFootnoteDefinition]) -> None:
        span = SourceSpan(self.start, self.end)
        children = self.positioned(context)
        if self.kind == 'item':
            parent.items.append(RawListItem(children, span, self.checked,
                                            line=context.line_at(self.start)))
            parent.loose |= self.loose
        elif self.kind == 'list':
            parent.children.append(RawList(tuple(self.items), self.number is not None,
                                           not self.loose, self.number, span))
        elif self.kind == 'footnote':
            notes.append(RawFootnoteDefinition(self.label, children, span,
                                               line=context.line_at(self.start)))
            if context.spec == MarkdownSpec.VFM:
                parent.children.append(FootnoteDefinitionPosition(
                    self.label, source=span, line=context.line_at(self.start)))
        elif self.alert is not None:
            parent.children.append(RawAlert(self.alert, children, span))
        elif self.kind == 'quote':
            parent.children.append(RawBlockQuote(children, span))
        else:
            raise AssertionError('cannot finish root')
        # A blank *within* a quote does not loosen the containing list.
        parent.pending_blank = self.pending_blank and self.kind != 'quote'
