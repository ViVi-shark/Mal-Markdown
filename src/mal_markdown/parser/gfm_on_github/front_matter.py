"""Recognize one YAML prefix before any Markdown rules consume lines."""
import re

from ...nodes import SourceSpan, GitHubYamlFrontMatter
from ...nodes.front_matter import MAX_DEPTH
from ..context import ParseContext

_FENCE = re.compile(r'^---[ \t]*(?:\n|\Z)', re.MULTILINE)


def front_matter(text: str, context: ParseContext) -> GitHubYamlFrontMatter | None:
    opening = _FENCE.match(text)
    if opening is None or (closing := _FENCE.search(text, opening.end())) is None:
        return None

    import yamlgreipr

    # Include the explicit document start so an empty or comment-only body
    # is one YAML document. Preserve the final newline for block scalars.
    source = text[:closing.start()]
    body = source[opening.end():]
    syntax = context._syntax
    try:
        if syntax is None:
            data = yamlgreipr.loads(source, max_depth=MAX_DEPTH)
        else:
            result = yamlgreipr.analyze(source, max_depth=MAX_DEPTH, start=opening.end())
            data = result.document
    except yamlgreipr.YAMLError:
        return None

    if data is None and all(not s or s.startswith('#')
                            for s in (line.lstrip(' \t') for line in body.split('\n'))):
        data = {}
    if not isinstance(data, dict):
        return None
    try:
        node = GitHubYamlFrontMatter(body, data, source=SourceSpan(0, closing.end()),
                               line=context.line_at(0))
    except (TypeError, ValueError):
        # The decoded YAML graph cannot be represented by the metadata tree.
        return None

    if syntax is not None:
        for fence in (opening, closing):
            start = syntax.original(fence.start())
            syntax.marker('front_matter', start, start + 3)
        for span in result.highlights:
            syntax.tagged('yaml.', span.tags, syntax.original(span.start),
                          syntax.original(span.end))
    return node
