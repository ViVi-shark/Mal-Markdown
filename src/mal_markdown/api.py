"""Convenience composition of Markdown parsing and AST serialization."""
from .parser import MarkdownSpec, parse_ast
from .serializers import JsonObject, JsonSerializer, TextWriter
# Runtime evaluation of the recursive JsonObject alias needs this name.
from .serializers.json import JsonValue as JsonValue


def parse(source: str, *, spec: str = MarkdownSpec.COMMONMARK,
          line_numbers: bool = False, vfm_math: bool = True) -> JsonObject:
    """Parse a Markdown document into a fresh JSON-compatible dictionary."""
    return JsonSerializer().to_dict(parse_ast(
        source, spec=spec, line_numbers=line_numbers, vfm_math=vfm_math))


def parse_json(
    source: str, *, indent: int | None = None, spec: str = MarkdownSpec.COMMONMARK,
    line_numbers: bool = False, vfm_math: bool = True,
) -> str:
    """Parse Markdown into Unicode JSON (compact by default, no final LF)."""
    document = parse_ast(source, spec=spec, line_numbers=line_numbers, vfm_math=vfm_math)
    return JsonSerializer().to_json(document, indent=indent)


def dump_json(
    source: str, fp: TextWriter, *, indent: int | None = None,
    spec: str = MarkdownSpec.COMMONMARK,
    line_numbers: bool = False, vfm_math: bool = True,
) -> None:
    """Parse Markdown and write JSON fragments to a caller-owned text sink.

    No final LF is added. The sink is neither flushed nor closed. Parsing and
    AST-to-dictionary conversion finish before writing; write errors propagate.
    """
    document = parse_ast(source, spec=spec, line_numbers=line_numbers, vfm_math=vfm_math)
    JsonSerializer().dump(document, fp, indent=indent)
