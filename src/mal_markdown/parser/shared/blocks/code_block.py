"""Indented and fenced code block recognition and literal accumulation."""

import re
from dataclasses import dataclass, field

from ..common.escapes import decode_escapes_and_entities
from ...context import ParseContext
from ...vfm.attributes import suffix_attributes
from ...spec import features_for
from ....nodes import CodeBlock, MathBlock, SourceSpan
from ...source import LineScanner
from .base import Continuation
from .state import BlockState, Frame

_FENCE = re.compile(r"(`{3,}|~{3,})(.*)")


@dataclass(slots=True)
class FencedFrame(Frame):
    marker: str = ""
    length: int = 0
    indent: int = 0
    info: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)


def _is_math(frame: FencedFrame, context: ParseContext) -> bool:
    return features_for(context.spec).github_math and frame.info == 'math'


def fence_match(line: LineScanner) -> re.Match[str] | None:
    if line.indent >= 4:
        return None
    match = _FENCE.fullmatch(line.content)
    if match is None or (match[1][0] == "`" and "`" in match[2]):
        return None
    return match


class FencedCodeRule:
    def try_start(self, state: BlockState, context: ParseContext) -> bool:
        line = state.line
        match = fence_match(line)
        if match is None:
            return False
        info = match[2].strip(" \t")
        original_info = info
        attrs: dict[str, str] = {}
        attr_start = None
        if features_for(context.spec).vfm_rules and (suffix := suffix_attributes(info)):
            prefix, properties, offset = suffix
            if prefix and prefix[-1:] != "{" and offset > len(info.split()[0]):
                info, attrs, attr_start = prefix, dict(properties), offset
        frame = FencedFrame(
            line.line.start, line.line.start, marker=match[1][0],
            length=len(match[1]), indent=line.indent,
            info=decode_escapes_and_entities(info) if info else None, attributes=attrs,
        )
        if (syntax := context._syntax) is not None:
            start = syntax.content_start(line)
            kind = 'math' if _is_math(frame, context) else 'code'
            syntax.marker(kind, start, start + frame.length)
            if info:
                end = start + len(line.content.rstrip(' \t'))
                begin = end - len(original_info)
                syntax.content('code.info', begin, begin + len(info))
                if attr_start is not None:
                    syntax.marker('attribute', begin + attr_start, end)
        state.begin(self, frame, context)
        state.consume()
        return True

    def try_continue(self, state: BlockState, frame: Frame, context: ParseContext) -> Continuation:
        assert isinstance(frame, FencedFrame)
        line = state.line
        candidate = line.content.rstrip(" \t")
        if (line.indent < 4 and len(candidate) >= frame.length
                and all(c == frame.marker for c in candidate)):
            if (syntax := context._syntax) is not None:
                start = syntax.content_start(line)
                kind = 'math' if _is_math(frame, context) else 'code'
                syntax.marker(kind, start, start + len(candidate))
            state.consume()
            return Continuation.CLOSE_CONSUMED
        if context._syntax is not None:
            kind = 'math.block' if _is_math(frame, context) else 'code.block'
            context._syntax.literal(kind, line, frame.indent)
        state.consume(line.strip_indent(frame.indent) + "\n")
        return Continuation.CONTINUE

    def finalize(self, state: BlockState, frame: Frame, context: ParseContext) -> None:
        assert isinstance(frame, FencedFrame)
        if _is_math(frame, context):
            text = ''.join(frame.lines).removesuffix('\n')
            state.blocks.append(MathBlock(text, source=frame.span))
            return
        state.blocks.append(CodeBlock(
            text="".join(frame.lines), info=frame.info, source=frame.span,
            attributes=frame.attributes,
        ))


@dataclass(slots=True)
class IndentedFrame(Frame):
    pending: list[str] = field(default_factory=list)
    last_content_end: int = 0


class IndentedCodeRule:
    def try_start(self, state: BlockState, context: ParseContext) -> bool:
        line = state.line
        if line.blank or line.indent < 4 or state.frame is not None:
            return False
        frame = IndentedFrame(line.line.start, line.line.start, last_content_end=line.line.end)
        state.begin(self, frame, context)
        if context._syntax is not None:
            context._syntax.literal('code.block', line, 4)
        state.consume(line.strip_indent(4) + "\n")
        return True

    def try_continue(self, state: BlockState, frame: Frame, context: ParseContext) -> Continuation:
        assert isinstance(frame, IndentedFrame)
        line = state.line
        if line.blank:
            frame.pending.append(line.strip_indent(4) + "\n")
            state.consume()
            return Continuation.CONTINUE
        if line.indent < 4:
            return Continuation.NO_MATCH
        frame.lines.extend(frame.pending)
        frame.pending.clear()
        frame.last_content_end = line.line.end
        if context._syntax is not None:
            context._syntax.literal('code.block', line, 4)
        state.consume(line.strip_indent(4) + "\n")
        return Continuation.CONTINUE

    def finalize(self, state: BlockState, frame: Frame, context: ParseContext) -> None:
        assert isinstance(frame, IndentedFrame)
        state.blocks.append(CodeBlock(text="".join(frame.lines),
                                      source=SourceSpan(frame.start, frame.last_content_end)))
