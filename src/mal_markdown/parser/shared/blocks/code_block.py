"""Indented and fenced code block recognition and literal accumulation."""

import re
from dataclasses import dataclass, field

from ..common.escapes import decode_escapes_and_entities
from ...context import ParseContext
from ...vfm.code import parse_code_info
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
    language: str | None = None
    caption: str | None = None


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
        parsed = parse_code_info(info) if features_for(context.spec).vfm_rules else None
        frame = FencedFrame(
            line.line.start, line.line.start, marker=match[1][0],
            length=len(match[1]), indent=line.indent,
            info=(parsed.info or None) if parsed is not None else (
                decode_escapes_and_entities(info) if info else None),
            attributes=parsed.attributes if parsed is not None else {},
            language=parsed.language if parsed is not None else None,
            caption=parsed.caption if parsed is not None else None,
        )
        if (syntax := context._syntax) is not None:
            start = syntax.content_start(line)
            kind = 'math' if _is_math(frame, context) else 'code'
            syntax.marker(kind, start, start + frame.length)
            if info:
                end = start + len(line.content.rstrip(' \t'))
                begin = end - len(info)
                if parsed is not None and parsed.attribute_range is not None:
                    a, b = parsed.attribute_range
                    syntax.content('code.info', begin, begin + a)
                    syntax.marker('attribute', begin + a, begin + b)
                    syntax.content('code.info', begin + b, end)
                else:
                    syntax.content('code.info', begin, end)
                if parsed is not None:
                    if parsed.language_range is not None:
                        a, b = parsed.language_range
                        syntax.content('code.language', begin + a, begin + b)
                    for a, b in parsed.caption_ranges:
                        syntax.content('code.caption', begin + a, begin + b)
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
            attributes=frame.attributes, language=frame.language, caption=frame.caption,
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
