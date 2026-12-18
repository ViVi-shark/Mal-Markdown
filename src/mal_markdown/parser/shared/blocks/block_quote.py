"""Recognition of a quote marker and its optional one-column padding."""
from ...source import LineScanner, SourceLine


def quote_prefix(line: LineScanner) -> SourceLine | None:
    if line.indent >= 4 or line.first != '>':
        return None
    rest = LineScanner(line.after_prefix(1))
    return rest.after_columns(1)
