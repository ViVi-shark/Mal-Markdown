"""Resolve annotations, check exact nontrivial duplicate bodies and fd ownership."""
import ast
import collections
import importlib
import inspect
import os
import pathlib
import tempfile
import typing
from unittest.mock import patch

files = sorted(pathlib.Path('src').rglob('*.py'))
resolved = 0
errors = []
duplicates = collections.defaultdict(list)

def check(obj, label):
    global resolved
    try:
        typing.get_type_hints(obj)
        resolved += 1
    except Exception as exc:
        errors.append((label, type(exc).__name__, str(exc)))

for path in files:
    module = importlib.import_module('.'.join(path.relative_to('src').with_suffix('').parts).removesuffix('.__init__'))
    for name, obj in vars(module).items():
        if getattr(obj, '__module__', None) != module.__name__:
            continue
        if inspect.isfunction(obj):
            check(obj, module.__name__ + '.' + name)
        elif inspect.isclass(obj):
            check(obj, module.__name__ + '.' + name)
            for attr, fn in vars(obj).items():
                if isinstance(fn, (staticmethod, classmethod)):
                    fn = fn.__func__
                if isinstance(fn, property):
                    fn = fn.fget
                if inspect.isfunction(fn) and fn.__code__.co_filename == str(path.resolve()):
                    check(fn, module.__name__ + '.' + name + '.' + attr)
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body[1:] if ast.get_docstring(node) else node.body
            if len(body) >= 3:
                duplicates[tuple(ast.dump(q, include_attributes=False) for q in body)].append((str(path), node.lineno, node.name))
print('Resolved annotations:', resolved, 'errors:', errors)
print('Exact duplicate bodies (>=3 statements):', [v for v in duplicates.values() if len(v) > 1])
for scope in ('src', 'tests', 'audits'):
    paths = list(pathlib.Path(scope).rglob('*.py'))
    failures = []
    for path in paths:
        try:
            text = path.read_text(encoding='utf-8')
            ast.parse(text, feature_version=(3, 11))
            compile(text, str(path), 'exec')
        except (SyntaxError, ValueError) as exc:
            failures.append((str(path), str(exc)))
    print('Syntax', scope, len(paths), 'failures:', failures)

from mal_markdown.cli.io import _write_file
captured = []
def fail(fd, *args, **kwargs):
    captured.append(fd)
    raise OSError('injected fdopen failure')
with tempfile.TemporaryDirectory() as directory:
    path = pathlib.Path(directory) / 'out'
    path.write_bytes(b'old')
    try:
        with patch('mal_markdown.cli.io.os.fdopen', side_effect=fail):
            _write_file(path, b'new')
    except OSError as exc:
        print('Injected:', exc)
    print('Old file preserved:', path.read_bytes() == b'old', 'temp files cleaned:', list(path.parent.iterdir()) == [path])
    fd = captured[0]
    try:
        os.fstat(fd)
    except OSError:
        print('FD closed')
    else:
        print('FD still open (audit closes it)')
        os.close(fd)
