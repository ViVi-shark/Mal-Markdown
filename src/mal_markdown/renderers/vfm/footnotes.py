"""Document-local VFM footnote projection plan, built from visible AST nodes.

No mutable state is shared across renderings. Numbering is independent of
indentation, streaming chunk boundaries and the order of definitions.
"""
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TypeAlias

from ...nodes import (
    Document, FootnoteDefinition, FootnoteDefinitionPosition, FootnoteReference,
    Heading, Image, InlineFootnote, InlineNode, ListBlock, Node, Paragraph, Section, Table,
    TableRow,
)

NoteCall: TypeAlias = FootnoteReference | InlineFootnote
Caption: TypeAlias = Callable[[Paragraph], tuple[InlineNode, ...] | None]


@dataclass(slots=True, eq=False)
class Note:
    key: str
    definition: FootnoteDefinition | None = None
    inline: InlineFootnote | None = None
    number: int = 0
    calls: int = 0
    seen: bool = False

    @property
    def has_body(self) -> bool:
        return self.definition is not None or self.inline is not None

    @property
    def origin(self) -> Node | None:
        return self.definition if self.definition is not None else self.inline

    def body(self) -> tuple[Node, ...]:
        if self.inline is not None:
            return self.inline.contents
        if self.definition is not None:
            return self.definition.contents
        return ()

    def inline_body(self) -> tuple[Node, ...]:
        body = self.body()
        # VFM's DPUB and GCPM handlers use the first paragraph directly;
        # if there is no leading paragraph they use the entire block body.
        return body[0].contents if body and isinstance(body[0], Paragraph) else body

    @property
    def endnote_id(self) -> str:
        return f'fn{self.number}' if self.number else f'fn-{self.key}'


@dataclass(frozen=True, slots=True)
class Call:
    note: Note
    ordinal: int
    numbered: bool = True

    @property
    def call_id(self) -> str:
        if not self.numbered:
            return f'fnref-{self.note.key}'
        return f'fnref{self.note.number}' + (f'-{self.ordinal}' if self.ordinal else '')


@dataclass(frozen=True, slots=True)
class Site:
    node: NoteCall
    anchor: int | None


@dataclass(frozen=True, slots=True)
class After:
    anchor: int


Event: TypeAlias = Site | After | FootnoteDefinitionPosition


def walk(nodes: tuple[Node, ...], caption: Caption,
         barrier: int | None = None, *, reverse_tables: bool = False) -> Iterator[Event]:
    """Yield visible calls/placements in rendering order, with DPUB anchors.

    List and table are placement barriers: their asides follow the outer
    block, not an invalid child of ul/ol/table. Section headings have a
    separate after-heading slot. Image descriptions are not rendered inline.
    """
    stack: list[tuple[Node | After, int | None]] = [
        (node, barrier) for node in reversed(nodes)
    ]
    while stack:
        node, parent = stack.pop()
        if isinstance(node, After):
            yield node
            continue
        if isinstance(node, (FootnoteReference, InlineFootnote)):
            yield Site(node, parent)
            continue
        if isinstance(node, FootnoteDefinitionPosition):
            yield node
            continue
        if isinstance(node, Image):
            continue
        if isinstance(node, Section):
            stack.extend((child, parent) for child in reversed(node.contents))
            if parent is None:
                stack.append((After(id(node)), None))
            stack.extend((child, parent or id(node)) for child in reversed(node.heading))
            continue
        children: tuple[Node, ...] = getattr(node, 'contents', ())
        if isinstance(node, Paragraph):
            selected = caption(node)
            if selected is not None:
                children = selected
                # Direct calls inside figcaption fall outside the DPUB
                # insertion search; the reference appends them at root.
                if parent is None:
                    stack.extend((child, None) for child in reversed(children))
                    continue
        if isinstance(node, (Paragraph, Heading, Table, ListBlock)) and parent is None:
            parent = id(node)
            stack.append((After(parent), None))
        if reverse_tables and isinstance(node, (Table, TableRow)):
            stack.extend((child, parent) for child in children)
        else:
            stack.extend((child, parent) for child in reversed(children))


class FootnotePlan:
    def __init__(self, document: Document, mode: str, caption: Caption) -> None:
        self.mode = mode
        self.caption = caption
        self.definitions: dict[str, FootnoteDefinition] = {}
        for definition in document.footnotes:
            self.definitions.setdefault(definition.label.lower().upper(), definition)
        self.notes: dict[str, Note] = {}
        self.inline_keys: dict[int, Note] = {}
        self.call_map: dict[int, list[Call]] = {}
        self._render_counts: dict[int, int] = {}
        self.endnotes: list[Note] = []
        self.placements: dict[int, Note] = {}
        self.after: dict[int, list[Note]] = {}
        self.trailing: list[Note] = []
        self._synthetic = 1
        self._counter = 0
        if mode == 'pandoc':
            self._pandoc(document)
        elif mode == 'dpub':
            self._dpub(document)
        else:
            self._gcpm(document)

    def _get(self, node: NoteCall) -> Note | None:
        if isinstance(node, InlineFootnote):
            note = self.inline_keys.get(id(node))
            if note is None:
                while (str(self._synthetic) in self.definitions
                       or str(self._synthetic) in self.notes):
                    self._synthetic += 1
                key = str(self._synthetic)
                self._synthetic += 1
                note = self.notes[key] = self.inline_keys[id(node)] = Note(key, inline=node)
            return note
        key = node.label.lower()
        note = self.notes.get(key)
        if note is None:
            definition = self.definitions.get(key.upper())
            if definition is None and self.mode != 'pandoc':
                return None
            note = self.notes[key] = Note(key, definition=definition)
        return note

    def _number_call(self, node: NoteCall, note: Note) -> None:
        # A custom class or href in Pandoc can suppress the official HAST
        # selector, leaving the original label-based reference.
        numbered = not (self.mode == 'pandoc' and isinstance(node, FootnoteReference)
                        and ('footnote-ref' not in node.attributes.get(
                            'class', 'footnote-ref').split()
                             or not node.attributes.get('href', '#fn-' + note.key)
                             .startswith('#fn-')))
        if not numbered:
            self.call_map.setdefault(id(node), []).append(Call(note, 0, False))
            return
        if not note.number:
            self._counter += 1
            note.number = self._counter
        self.call_map.setdefault(id(node), []).append(Call(note, note.calls))
        note.calls += 1

    def _pandoc_body(self, note: Note) -> Iterator[Event]:
        body = note.body()
        if note.inline is not None:
            yield from walk(body, self.caption)
        elif body and isinstance(body[-1], Paragraph):
            yield from walk(body[:-1], self.caption)
            # The backlink makes the final paragraph no longer image-only.
            yield from walk(body[-1].contents, self.caption)
        else:
            yield from walk(body, self.caption)

    def _pandoc(self, document: Document) -> None:
        for event in walk(document.contents, self.caption):
            if isinstance(event, Site) and (note := self._get(event.node)) is not None:
                self._number_call(event.node, note)
        # VFM's footer includes definitions referenced from the main body;
        # newly discovered calls inside those definitions can get numbers, but
        # do not cause additional endnote bodies to be appended.
        self.endnotes = [note for note in self.notes.values() if note.has_body]
        for note in self.endnotes:
            for event in self._pandoc_body(note):
                if isinstance(event, Site) and (child := self._get(event.node)) is not None:
                    self._number_call(event.node, child)

    def _dpub_events(self, note: Note, *, reverse_tables: bool = False) -> Iterator[Event]:
        yield from walk(note.inline_body(), self.caption, id(note),
                        reverse_tables=reverse_tables)
        yield After(id(note))

    def _dpub(self, document: Document) -> None:
        # First collect reachable notes and placement slots, independent of
        # whether the definition appears before or after the first call.
        main = list(walk(document.contents, self.caption))
        discovered: list[Note] = []

        # Handler order is reverse for rows/cells in the pinned mdast
        # converter. DPUB later fixes the numbers, but retains duplicate
        # suffixes from that original order.
        original_order = [walk(document.contents, self.caption, reverse_tables=True)]
        ordinals: dict[int, list[int]] = {}
        while original_order:
            event = next(original_order[-1], None)
            if event is None:
                original_order.pop()
                continue
            if not isinstance(event, Site):
                continue
            note = self._get(event.node)
            if note is None:
                continue
            ordinals.setdefault(id(event.node), []).append(note.calls)
            note.calls += 1
            if note.seen:
                continue
            note.seen = True
            discovered.append(note)
            original_order.append(self._dpub_events(note, reverse_tables=True))

        # Placement order, unlike handler order, follows the visible tree.
        scheduled: set[Note] = set()
        for events in (iter(main), *(self._dpub_events(note) for note in discovered)):
            for event in events:
                if not isinstance(event, Site) or not isinstance(event.node, InlineFootnote):
                    continue
                note = self.inline_keys.get(id(event.node))
                if note is None or note in scheduled:
                    continue
                scheduled.add(note)
                if event.anchor is None:
                    self.trailing.append(note)
                else:
                    self.after.setdefault(event.anchor, []).append(note)
        placed: set[str] = set()
        for event in main:
            if isinstance(event, FootnoteDefinitionPosition):
                key = event.label.lower()
                note = self.notes.get(key)
                if note is not None and note.definition is not None and key not in placed:
                    self.placements[id(event)] = note
                    placed.add(key)
        # Manually built ASTs may have definitions but no placement nodes.
        self.trailing.extend(note for note in discovered
                             if note.definition is not None and note.key not in placed)
        # Then number calls in the projected reading order, including asides.
        stack: list[Iterator[Event]] = [
            (event for note in self.trailing for event in self._dpub_events(note)), iter(main)
        ]
        while stack:
            event = next(stack[-1], None)
            if event is None:
                stack.pop()
            elif isinstance(event, Site):
                if id(event.node) not in ordinals:
                    continue
                note = self._get(event.node)
                if note is not None:
                    if not note.number:
                        self._counter += 1
                        note.number = self._counter
                    calls = self.call_map.setdefault(id(event.node), [])
                    suffixes = ordinals[id(event.node)]
                    ordinal = suffixes[min(len(calls), len(suffixes) - 1)]
                    calls.append(Call(note, ordinal))
            elif isinstance(event, After):
                stack.extend(self._dpub_events(note)
                             for note in reversed(self.after.get(event.anchor, ())))
            elif (note := self.placements.get(id(event))) is not None:
                stack.append(self._dpub_events(note))

    def _gcpm(self, document: Document) -> None:
        # A single iterative DFS; even cyclic definitions expand at most once.
        stack = [walk(document.contents, self.caption, reverse_tables=True)]
        while stack:
            event = next(stack[-1], None)
            if event is None:
                stack.pop()
            elif isinstance(event, Site) and (note := self._get(event.node)) is not None:
                ordinal = note.calls
                self.call_map.setdefault(id(event.node), []).append(Call(note, ordinal))
                note.calls += 1
                if ordinal == 0:
                    stack.append(walk(note.inline_body(), self.caption, reverse_tables=True))

    def call(self, node: NoteCall, *, consume: bool = False, offset: int = 0) -> Call | None:
        key = id(node)
        calls = self.call_map.get(key)
        if not calls:
            return None
        index = self._render_counts.get(key, 0)
        if consume:
            self._render_counts[key] = index + 1
        return calls[min(index + offset, len(calls) - 1)]
