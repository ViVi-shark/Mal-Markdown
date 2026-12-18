"""Compare product function complexity with radon 6.0.1 (development only)."""
import argparse
import json
from collections import Counter
from pathlib import Path

from radon.complexity import cc_rank, cc_visit
from radon.visitors import Function


def measure(root: Path) -> dict:
    rows = [dict(file=str(path.relative_to(root)), function=entry.fullname,
                 complexity=entry.complexity, rank=cc_rank(entry.complexity))
            for path in sorted((root / 'src').rglob('*.py'))
            for entry in cc_visit(path.read_text(encoding='utf-8'))
            if isinstance(entry, Function)]
    return dict(functions=len(rows), ranks=dict(Counter(x['rank'] for x in rows)),
                max=max(x['complexity'] for x in rows),
                rows=sorted(rows, key=lambda x: (-x['complexity'], x['file'], x['function'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    args = parser.parse_args()
    print(json.dumps(dict(before=measure(args.baseline), after=measure(Path.cwd())), indent=2))
