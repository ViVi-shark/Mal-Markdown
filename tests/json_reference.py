"""Independent, iterative test-only JSON oracle using stdlib scalar escaping."""
import hashlib
import json
from collections.abc import Iterator


def fragments(value: object, indent: int | None = None) -> Iterator[str]:
    stack = [("value", value, 0)]
    while stack:
        kind, item, depth = stack.pop()
        if kind == "literal":
            yield item
            continue
        if kind == "prefix":
            yield item
            if indent is not None:
                yield "\n" + " " * (indent * depth)
            continue
        if kind == "close":
            if indent is not None:
                yield "\n" + " " * (indent * depth)
            yield item
            continue
        if not isinstance(item, (dict, list)):
            yield json.dumps(item, ensure_ascii=False)
            continue
        opening, closing = ('{', '}') if isinstance(item, dict) else ('[', ']')
        yield opening
        if not item:
            yield closing
            continue
        stack.append(("close", closing, depth))
        entries = list(item.items()) if isinstance(item, dict) else list(enumerate(item))
        for index in range(len(entries) - 1, -1, -1):
            key, child = entries[index]
            stack.append(("value", child, depth + 1))
            if isinstance(item, dict):
                stack.append(("literal", json.dumps(key, ensure_ascii=False)
                              + (':' if indent is None else ': '), depth))
            stack.append(('prefix', ',' if index else '', depth + 1))


def digest(value: object, indent: int | None = None) -> str:
    result = hashlib.sha256()
    for fragment in fragments(value, indent):
        result.update(fragment.encode('utf-8'))
    return result.hexdigest()
