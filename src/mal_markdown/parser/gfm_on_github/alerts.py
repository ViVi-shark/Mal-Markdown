"""Only a stand-alone marker on the first line of a root quote starts an alert."""
import re

from ..source import SourceLine

_MARKER = re.compile(r'[ \t]*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*',
                     re.IGNORECASE | re.ASCII)


def alert_kind(line: SourceLine) -> str | None:
    match = _MARKER.fullmatch(line.text)
    return match[1].lower() if match else None
