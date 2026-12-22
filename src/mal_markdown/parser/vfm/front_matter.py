"""VFM front matter recognition, YAML decoding and source highlighting."""
import re
from typing import cast

from ...nodes import SourceSpan, VfmYamlFrontMatter
from ...nodes.front_matter import MAX_DEPTH, YamlValue
from ..context import ParseContext

# The opening must be exact, after optional blank lines. remark-frontmatter
# consumes just three closing hyphens at the start of a line.
_OPEN = re.compile(r'^(?:[ \t]*\n)*---\n')
_CLOSE = re.compile(r'^---', re.MULTILINE)
_TAIL = re.compile(r'[ \t]*(?:\n|\Z)')


class VfmFrontMatterError(ValueError):
    """A recognized VFM YAML prefix is invalid or cannot be safely represented."""


def front_matter(text: str, context: ParseContext) -> VfmYamlFrontMatter | None:
    opening = _OPEN.match(text)
    if opening is None or (closing := _CLOSE.search(text, opening.end())) is None:
        return None

    import yamlgreipr

    start = opening.end() - 4
    body = text[opening.end():closing.start()]
    # An explicit YAML document start allows empty and comment-only documents.
    source = text[start:closing.start()]
    syntax = context._syntax
    try:
        if syntax is None:
            data = yamlgreipr.loads(source, schema='core', max_depth=MAX_DEPTH)
        else:
            result = yamlgreipr.analyze(source, schema='core', max_depth=MAX_DEPTH, start=4)
            data = result.document
        end = closing.end()
        # Include the closing line ending only when it has no Markdown suffix.
        tail = _TAIL.match(text, end)
        if tail is not None:
            end = tail.end()
        node = VfmYamlFrontMatter(body, cast(YamlValue, data),
                              source=SourceSpan(start, end), line=context.line_at(start))
    except yamlgreipr.YAMLDecodeError as exc:
        line = text.count('\n', 0, start) + exc.lineno
        raise VfmFrontMatterError(
            f'invalid VFM front matter: {exc.msg} (line {line}, column {exc.colno})'
        ) from exc
    except (yamlgreipr.YAMLError, TypeError, ValueError, RecursionError) as exc:
        line = text.count('\n', 0, start) + 1
        raise VfmFrontMatterError(f'invalid VFM front matter at line {line}: {exc}') from exc

    if syntax is not None:
        for offset in (start, closing.start()):
            syntax.marker('front_matter', syntax.original(offset), syntax.original(offset + 3))
        for span in result.highlights:
            syntax.tagged('yaml.', span.tags, syntax.original(start + span.start),
                          syntax.original(start + span.end))
    return node
