"""Versioned syntax highlight JSON, independent of the semantic AST schema."""
import jsongreipr

from ._highlight import highlight
from .parser.spec import MarkdownSpec, normalize_spec
from .serializers.json import _validate_indent


def highlight_json(source: str, *, spec: str = MarkdownSpec.COMMONMARK,
                   indent: int | None = None, start: int = 0, end: int | None = None,
                   vfm_math: bool = True) -> str:
    """Encode source highlights as Unicode JSON with no trailing newline."""
    _validate_indent(indent)
    grammar = normalize_spec(spec)
    payload = {
        'version': 1, 'spec': grammar.value, 'offset_unit': 'codepoint',
        'spans': [{'start': s.start, 'end': s.end, 'tags': list(s.tags)}
                  for s in highlight(source, spec=grammar, start=start, end=end,
                                     vfm_math=vfm_math)],
    }
    return jsongreipr.dumps(payload, ensure_ascii=False, indent=indent,
                            separators=(',', ':') if indent is None else None)
