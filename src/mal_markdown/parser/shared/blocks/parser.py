"""Phase 1: line-oriented container stack with reusable leaf rules."""
from collections.abc import Iterator, Mapping
from bisect import bisect_left
from itertools import chain, islice, tee
import re

from ..._syntax import Fragment, Segment
from ...gfm_on_github.alerts import alert_kind
from ...gfm_on_github.footnotes import definition as github_definition
from ...vfm.footnotes import definition as vfm_definition
from ...gfm_on_github.front_matter import front_matter
from ...vfm.front_matter import front_matter as vfm_yaml_front_matter
from ....nodes import VfmYamlFrontMatter, GitHubYamlFrontMatter, Shortcode, SourceSpan
from ...gfm_on_github.math import display_math
from ..common.references import normalize_label
from ...spec import features_for, normalize_spec
from ...context import ParseContext, check_line_numbers, resolve_context
from ...source import LineScanner, SourceLine, SourceReader
from ...gfm.tables import TableRule
from .base import BlockRule, Continuation
from .block_quote import quote_prefix
from .code_block import FencedCodeRule, IndentedCodeRule, IndentedFrame, fence_match
from .containers import ContainerFrame
from .heading import AtxHeadingRule, try_setext, try_vfm_heading_attributes, atx_match
from .html_block import HtmlBlockRule, html_block_type
from .list_block import ListMarker, list_marker
from .model import BlockDocument, RawFootnoteDefinition
from .paragraph import ParagraphRule
from .state import BlockState, Frame
from .thematic_break import ThematicBreakRule, is_thematic_break


class BlockParser:
    """Parse blocks for the selected specification; raw inline strings remain for phase 2."""

    def __init__(self, *, spec: str | None = None, line_numbers: bool | None = None) -> None:
        self.line_numbers = None if line_numbers is None else check_line_numbers(line_numbers)
        self.spec = None if spec is None else normalize_spec(spec)

    def parse(
        self, source: str, *, context: ParseContext | None = None, spec: str | None = None,
        line_numbers: bool | None = None,
    ) -> BlockDocument:
        """Return raw block structure and the collected reference definitions.

        Supply a context to share references; otherwise each call is isolated.
        """
        session = _BlockSession(resolve_context(
            context, self.spec if spec is None else spec,
            self.line_numbers if line_numbers is None else line_numbers,
        ))
        return session.parse(source)


class _BlockSession:
    """One document. Open containers are matched outermost to innermost."""

    def __init__(self, context: ParseContext) -> None:
        self.context = context
        self.notes: list[RawFootnoteDefinition] = []
        self.stack = [ContainerFrame('root', 0, 0)]
        self.state = BlockState()
        self.paragraph = ParagraphRule()
        features = features_for(context.spec)
        self.features = features
        self.lines: Iterator[SourceLine] = iter(())
        self.shortcode_closers: list[int] = []
        self.tasks = features.tasks
        self.table = TableRule() if features.tables else None
        self.rules: tuple[BlockRule[BlockState, Frame], ...] = (
            AtxHeadingRule(), FencedCodeRule(), HtmlBlockRule(),
            ThematicBreakRule(), IndentedCodeRule(),
        )
        self.state.on_start = self._start_leaf
        self._bind()

    @property
    def parent(self) -> ContainerFrame:
        return self.stack[-1]

    def _bind(self) -> None:
        self.state.blocks = self.parent.children
        self.state.task_item = self.parent if self.tasks and self.parent.kind == 'item' else None

    def _start_leaf(self) -> None:
        self.parent.start_child()

    def _close_leaf(self) -> None:
        frame = self.state.frame
        if isinstance(frame, IndentedFrame) and frame.pending:
            self.parent.pending_blank = True
        self.state.close(self.context)

    def _close_to(self, count: int) -> None:
        self._close_leaf()
        while len(self.stack) > count:
            frame = self.stack.pop()
            frame.finish(self.parent, self.context, self.notes)
        self._bind()

    def _push(self, frame: ContainerFrame) -> None:
        self._close_leaf()
        self.parent.start_child()
        self.stack.append(frame)
        self._bind()

    def parse(self, source: str) -> BlockDocument:
        try:
            reader = SourceReader(source)
            self.context.index_source(reader.text)
            first_link = len(self.context.link_definitions)
            metadata: VfmYamlFrontMatter | GitHubYamlFrontMatter | None
            if self.features.vfm_yaml_front_matter:
                metadata = vfm_yaml_front_matter(reader.text, self.context)
            elif self.features.github_front_matter:
                metadata = front_matter(reader.text, self.context)
            else:
                metadata = None
            self.context._vfm_math_enabled = self.context.vfm_math
            if (self.features.vfm_math and metadata is not None
                    and isinstance(metadata.data, Mapping)):
                settings = metadata.data.get('vfm')
                value = settings.get('math') if isinstance(settings, Mapping) else None
                if isinstance(value, bool):
                    self.context._vfm_math_enabled = value
            if self.features.vfm_shortcodes:
                self.shortcode_closers = [m.start() for m in re.finditer(r'(?=\]\])', reader.text)]
            self.lines = iter(reader)
            if metadata is not None:
                assert metadata.source is not None
                end = metadata.source.end
                self.lines = islice(self.lines, reader.text.count('\n', 0, end), None)
                if end and reader.text[end - 1] != '\n':
                    line = next(self.lines, None)
                    if line is not None and end < line.end:
                        rest = SourceLine(reader.text[end:line.end - int(line.has_ending)],
                                          end, line.end, line.number, line.has_ending)
                        self.lines = chain((rest,), self.lines)
            while (line := next(self.lines, None)) is not None:
                self._line(line)
            self._close_to(1)
            return BlockDocument(
                self.parent.positioned(self.context), self.context.references.snapshot(),
                front_matter=metadata,
                footnotes=tuple(sorted(self.notes, key=lambda note: note.source.start)),
                link_definitions=tuple(self.context.link_definitions[first_link:]),
                line=self.context.line_at(0),
            )
        finally:
            # Break the bound-method cycle even when a rule raises.
            self.state.on_start = lambda: None

    def _match(self, line: SourceLine) -> tuple[int, SourceLine]:
        """Return count of matched containers and residual line at first failure."""
        for i, frame in enumerate(self.stack[1:], 1):
            if frame.kind == 'list':
                continue
            scanner = LineScanner(line)
            if frame.kind == 'quote':
                rest = quote_prefix(scanner)
                if rest is None:
                    return i, line
                if (syntax := self.context._syntax) is not None:
                    start = syntax.content_start(scanner)
                    syntax.marker('quote', start, start + 1)
                line = rest
            elif frame.kind in ('item', 'footnote'):
                if scanner.blank:
                    line = scanner.after_columns(min(scanner.indent, frame.width))
                elif not frame.has_child and frame.pending_blank:
                    return i, line
                elif scanner.indent >= frame.width:
                    line = scanner.after_columns(frame.width)
                else:
                    return i, line
        return len(self.stack), line

    def _touch(self, line: SourceLine) -> None:
        for frame in self.stack:
            frame.end = line.end

    def _sibling(self, line: LineScanner, parent: ContainerFrame) -> ListMarker | None:
        if parent.kind != 'list' or is_thematic_break(line):
            return None
        marker = list_marker(line)
        if (marker and marker.delimiter == parent.delimiter
                and marker.ordered == (parent.number is not None)):
            return marker
        return None

    def _note_definition(self, line: LineScanner) -> re.Match[str] | None:
        if self.features.github_footnotes:
            return github_definition(line)
        if self.features.vfm_footnotes:
            return vfm_definition(line)
        return None

    def _interrupts(self, line: LineScanner) -> bool:
        if line.blank:
            return True
        if line.indent >= 4:
            return False
        if (self._note_definition(line)
                or (self.features.github_math and line.content.startswith('$$'))):
            return True
        text = line.content
        marker = list_marker(line)
        return bool(quote_prefix(line) is not None or atx_match(line)
                    or fence_match(line)
                    or html_block_type(text, self.context.spec) in (1, 2, 3, 4, 5, 6)
                    or is_thematic_break(line) or (marker and marker.interrupts()))

    def _open_item(self, marker: ListMarker, scanner: LineScanner) -> SourceLine:
        line = scanner.line
        if (syntax := self.context._syntax) is not None:
            start = syntax.content_start(scanner)
            syntax.marker('list', start, start + marker.length)
        self._push(ContainerFrame('item', line.start, line.end, width=marker.width))
        return marker.remainder

    def _resume_containers(self, physical: SourceLine) -> bool:
        """Match open containers; return True if lazy text consumed the line."""
        matched, rest = self._match(physical)
        scanner = LineScanner(rest)
        if matched < len(self.stack):
            sibling = self._sibling(scanner, self.stack[matched - 1])
            if (self.state.rule is self.paragraph and sibling is None
                    and not self._interrupts(scanner)
                    and not (self.stack[matched - 1].kind == 'list' and list_marker(scanner))):
                # A paragraph can omit any number of enclosing prefixes.
                self.state.scanner = scanner
                self.state.continue_open(self.context)
                self._touch(physical)
                return True
            self._close_to(matched)
            if self.parent.kind == 'list':
                if sibling is None:
                    self._close_to(matched - 1)
                else:
                    rest = self._open_item(sibling, scanner)
        self.state.scanner = scanner if scanner.line is rest else LineScanner(rest)
        self._touch(physical)
        return False

    def _continue_literal(self) -> bool:
        """An open literal block gets the residual line before new starts."""
        if self.state.frame is None or self.state.rule is self.paragraph:
            return False
        if self.table is not None and self.state.rule is self.table:
            line = self.state.line
            if (self._interrupts(line) or line.indent >= 4 or list_marker(line)
                    or html_block_type(line.content, self.context.spec) == 7):
                self._close_leaf()
                return False
        result = self.state.continue_open(self.context)
        if result is not Continuation.CONTINUE:
            self._close_leaf()
        return result is not Continuation.NO_MATCH

    def _line(self, physical: SourceLine) -> None:
        """Dispatch one physical line in CommonMark precedence order."""
        if self._resume_containers(physical) or self._continue_literal():
            return
        self._start_blocks(physical)

    def _residual(self, physical: SourceLine) -> SourceLine | None:
        matched, rest = self._match(physical)
        return rest if matched == len(self.stack) else None

    def _math(self, line: LineScanner) -> bool:
        if line.indent >= 4 or not line.content.startswith('$$'):
            return False
        # Buffer only lines inspected by this candidate. Commit on success.
        self.lines, lookahead = tee(self.lines)
        syntax = self.context._syntax
        checkpoint = len(syntax.captures) if syntax is not None else 0
        math = display_math(line, lookahead, self._residual, syntax)
        if math is None:
            # Discard quote markers matched only by speculative lookahead.
            if syntax is not None:
                del syntax.captures[checkpoint:]
            return False
        self.lines = lookahead
        # A trailing hard-break marker separates the preceding paragraph
        # from a display formula in the documented GitHub example.
        frame = self.state.frame
        if self.state.rule is self.paragraph and frame is not None and frame.lines:
            last = frame.lines[-1]
            if (len(last) - len(last.rstrip('\\'))) % 2:
                if syntax is not None:
                    end = syntax.content_starts[frame.line_starts[-1]] + len(last)
                    syntax.marker('hard_break', end - 1, end)
                frame.lines[-1] = last[:-1]
        self.state.emit(math, self.context)
        assert math.source is not None
        for container in self.stack:
            container.end = math.source.end
        return True

    def _shortcode(self, line: LineScanner) -> bool:
        """Recognize a block shortcode, committing lookahead only on success."""
        if line.indent or not line.content.startswith('[['):
            return False
        first = line.line
        start = first.start + first.text_offset
        index = bisect_left(self.shortcode_closers, start + 2)
        if index == len(self.shortcode_closers):
            return False
        limit = self.shortcode_closers[index]
        self.lines, ahead = tee(self.lines)
        syntax = self.context._syntax
        checkpoint = len(syntax.captures) if syntax is not None else 0
        residual = first
        offset = 2
        parts: list[str] = []
        segments: list[Segment] = []
        length = 0
        while True:
            raw = residual.text
            close = raw.find(']]', offset)
            text = raw[offset:close if close >= 0 else len(raw)]
            padding = max(0, residual._padding - offset)
            if syntax is not None and len(text) > padding:
                original = syntax.original(residual.start + residual.text_offset
                                           + max(0, offset - residual._padding))
                segments.append(Segment(length + padding, length + len(text), original))
            parts.append(text)
            length += len(text) + 1
            if close >= 0:
                break
            physical = next(ahead, None)
            if physical is None or physical.start > limit:
                if syntax is not None:
                    del syntax.captures[checkpoint:]
                return False
            next_line = self._residual(physical)
            if next_line is None:
                if syntax is not None:
                    del syntax.captures[checkpoint:]
                return False
            residual = next_line
            offset = 0
        inner = '\n'.join(parts)
        word = re.search(r'\S+', inner)
        if word is None:
            if syntax is not None:
                del syntax.captures[checkpoint:]
            return False
        tail = raw[close + 2:]
        if not tail.strip(' \t'):
            # Setext has precedence over shortcode tokenization in VFM.
            ahead, peek = tee(ahead)
            following = next(peek, None)
            saved = len(syntax.captures) if syntax is not None else 0
            candidate = self._residual(following) if following is not None else None
            if syntax is not None:
                del syntax.captures[saved:]
            if candidate is not None:
                scanner = LineScanner(candidate)
                if scanner.indent < 4 and re.fullmatch(r'(?:=+|-+)[ \t]*', scanner.content):
                    if syntax is not None:
                        del syntax.captures[checkpoint:]
                    return False
        end = residual.start + residual.text_offset + close + 2 - residual._padding
        if syntax is not None:
            syntax.marker('shortcode', syntax.original(start), syntax.original(start + 2))
            fragment = Fragment(tuple(segments), syntax.captures, window=syntax.window)
            fragment.record('shortcode.identifier', word.start(), word.end())
            remainder = inner[word.end():]
            trimmed = remainder.strip()
            if trimmed:
                begin = word.end() + len(remainder) - len(remainder.lstrip())
                fragment.record('shortcode.arguments', begin, begin + len(trimmed))
            syntax.marker('shortcode', syntax.original(end - 2), syntax.original(end))
        self.lines = ahead
        self.state.emit(Shortcode(word[0], inner[word.end():].strip(),
                                  source=SourceSpan(start, end)), self.context)
        for container in self.stack:
            container.end = residual.end
        if tail.strip(' \t'):
            rest = SourceLine(tail, end, residual.end, residual.number, residual.has_ending)
            self.state.scanner = LineScanner(rest)
        return True

    def _start_blocks(self, physical: SourceLine) -> None:
        """Open containers and dispatch the remaining leaf content."""
        # Start containers repeatedly on the same physical line. A thematic
        # break wins over a list marker, and Setext wins inside a paragraph.
        while True:
            line = self.state.line
            if line.blank:
                self._close_leaf()
                # Empty item marker itself is not a separating blank line.
                if self.parent.has_child or self.parent.start != physical.start:
                    self.parent.pending_blank = True
                return
            if try_vfm_heading_attributes(self.state, self.context):
                return
            if self.state.rule is self.paragraph and try_setext(self.state, self.context):
                return
            if (self.table is not None and self.state.rule is self.paragraph
                    and self.table.try_start(self.state, self.context)):
                return
            if (self.features.vfm_shortcodes and self.state.rule is not self.paragraph
                    and self._shortcode(line)):
                if self.state.scanner is None:
                    return
                physical = self.state.line.line
                continue
            if self.features.github_math and line.first == '$' and self._math(line):
                return
            if self.features.github_footnotes or self.features.vfm_footnotes:
                note = self._note_definition(line)
                # VFM definitions do not interrupt an ordinary paragraph.
                if (note and self.parent.kind != 'footnote'
                        and (not self.features.vfm_footnotes
                             or self.state.rule is not self.paragraph)):
                    if (syntax := self.context._syntax) is not None:
                        start = syntax.content_start(line)
                        syntax.marker('footnote', start, start + note.start(1))
                        syntax.content('footnote.definition', start + note.start(1),
                                       start + note.end(1))
                        syntax.marker('footnote', start + note.end(1), start + note.end())
                    key = (note[1].lower() if self.features.vfm_footnotes
                           else normalize_label(note[1]))
                    self.context.footnotes.setdefault(key, note[1])
                    self._push(ContainerFrame('footnote', physical.start, physical.end,
                                              width=4, label=note[1]))
                    rest = LineScanner(line.after_prefix(note.end()))
                    self.state.scanner = LineScanner(rest.after_columns(rest.indent))
                    if self.state.line.blank:
                        return
                    continue
            quote = quote_prefix(line)
            marker = None if is_thematic_break(line) else list_marker(line)
            if quote is not None:
                if (syntax := self.context._syntax) is not None:
                    start = syntax.content_start(line)
                    syntax.marker('quote', start, start + 1)
                kind = (alert_kind(quote)
                        if self.features.github_alerts and self.parent.kind == 'root' else None)
                self._push(ContainerFrame('quote', physical.start, physical.end, alert=kind))
                if kind is not None:
                    if syntax is not None:
                        start = syntax.content_start(LineScanner(quote))
                        syntax.marker('alert', start, start + len(kind) + 3)
                    return
                self.state.scanner = LineScanner(quote)
                continue
            if (marker is not None
                    and (self.state.rule is not self.paragraph or marker.interrupts())):
                self._push(ContainerFrame('list', physical.start, physical.end,
                                          delimiter=marker.delimiter, number=marker.start))
                self.state.scanner = LineScanner(self._open_item(marker, line))
                continue
            if any(rule.try_start(self.state, self.context) for rule in self.rules):
                return
            if self.state.rule is self.paragraph:
                self.state.continue_open(self.context)
            else:
                self.paragraph.try_start(self.state, self.context)
            return


def parse_blocks(
    source: str, *, context: ParseContext | None = None, spec: str | None = None,
    line_numbers: bool | None = None,
) -> BlockDocument:
    """Parse blocks without interpreting the raw inline content."""
    return BlockParser().parse(source, context=context, spec=spec, line_numbers=line_numbers)
