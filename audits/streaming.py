"""Compare string and streaming JSON output in isolated Linux processes.

Run from the repository root: uv run --locked python audits/streaming.py
"""
import argparse
import hashlib
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path


class Sink:
    """Discard text after hashing UTF-8, without retaining the output."""

    def __init__(self):
        self.hash = hashlib.sha256()
        self.size = 0
        self.max_chunk = 0
        self.chunks = 0

    def write(self, text):
        data = text.encode('utf-8')
        self.hash.update(data)
        self.size += len(data)
        self.max_chunk = max(self.max_chunk, len(data))
        self.chunks += 1
        return len(text)


def make_document(case):
    from mal_markdown import parse_ast
    from mal_markdown.nodes import BlockQuote, Document, Paragraph, Text
    if case == 'synthetic':
        node = Paragraph((Text('x'),))
        for _ in range(5000):
            node = BlockQuote((node,))
        return Document((node,))
    return parse_ast(source_for(case))


def source_for(case):
    return {
        'quote': '> ' * 5000 + 'x',
        'strong': 'p ' + '*' * 10000 + 'x' + '*' * 10000,
        'image': '![' * 5000 + 'x' + '](/u)' * 5000,
        'technical': ('# Heading\n\n日本語 **bold** with [link](/u "title"), `code`.\n\n'
                      '- first\n- second\n\n') * 512,
        'plain': 'x' * 1048576,
    }[case]


def worker(case, mode, indent, memory):
    from mal_markdown import JsonSerializer
    from mal_markdown.cli import main as cli_main
    from tests.json_reference import digest, fragments
    resource.setrlimit(resource.RLIMIT_AS, (memory * 1024**2,) * 2)
    start = time.perf_counter()
    ser = JsonSerializer()
    sink = Sink()
    try:
        if mode == 'cli':
            with tempfile.TemporaryDirectory() as tmp:
                src, dst = Path(tmp)/'input.md', Path(tmp)/'output.json'
                src.write_bytes(source_for(case).encode('utf-8'))
                args = ['parse', str(src), '-o', str(dst)]
                if indent is not None:
                    assert indent == 2
                    args.append('--pretty')
                assert cli_main(args) == 0
                elapsed = time.perf_counter() - start
                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                with dst.open('rb') as stream:
                    while chunk := stream.read(1048576):
                        sink.hash.update(chunk)
                        sink.size += len(chunk)
                expected = Sink()
                for fragment in fragments(ser.to_dict(make_document(case)), indent):
                    expected.write(fragment)
                expected.write('\n')
                assert sink.hash.hexdigest() == expected.hash.hexdigest()
        else:
            document = make_document(case)
            start = time.perf_counter()
            if mode == 'dump':
                ser.dump(document, sink, indent=indent)
                elapsed = time.perf_counter() - start
                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            else:
                text = ser.to_json(document, indent=indent)
                elapsed = time.perf_counter() - start
                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                for i in range(0, len(text), 1048576):
                    sink.write(text[i:i+1048576])
                del text
            assert sink.hash.hexdigest() == digest(ser.to_dict(document), indent)
        return dict(status='PASS', seconds=elapsed, peak_rss_KiB=rss,
                    bytes=sink.size, sha256=sink.hash.hexdigest(),
                    fragments=sink.chunks if mode == 'dump' else None,
                    max_fragment_bytes=sink.max_chunk if mode == 'dump' else None)
    except MemoryError:
        return dict(status='MemoryError', seconds=time.perf_counter()-start,
                    peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('streaming-results.json'))
    parser.add_argument('--worker', nargs=4, metavar=('CASE', 'MODE', 'INDENT', 'MEMORY'))
    args = parser.parse_args()
    if args.worker:
        case, mode, indent, memory = args.worker
        print(json.dumps(worker(case, mode, None if indent == 'none' else int(indent),
                                int(memory))))
        return
    cases = [(case, mode, 2, 1536) for case in ('quote','strong','image','synthetic')
             for mode in ('dumps','dump')]
    cases += [(case, 'dump', 2, 768) for case in ('quote','strong','image','synthetic')]
    cases += [('quote','cli',2,768), ('image','cli',2,768)]
    cases += [(case, mode, indent, 768) for case in ('technical','plain')
              for indent in (None,2) for mode in ('dumps','dump')]
    rows = []
    for case, mode, indent, memory in cases:
        command = [sys.executable, str(Path(__file__).resolve()), '--worker', case, mode,
                   'none' if indent is None else str(indent), str(memory)]
        env = os.environ.copy()
        env['PYTHONPATH'] = os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p)
        try:
            child = subprocess.run(command, capture_output=True, text=True, env=env, timeout=60)
            result = json.loads(child.stdout) if not child.returncode else dict(
                status='FAIL', stderr=child.stderr, stdout=child.stdout)
        except subprocess.TimeoutExpired:
            result = dict(status='TIMEOUT')
        row = dict(case=case, mode=mode, indent=indent, memory_MiB=memory, **result)
        rows.append(row)
        print(json.dumps(row), flush=True)
        args.output.write_text(json.dumps(rows, indent=2)+'\n', encoding='utf-8')
    if any(row['status'] != 'PASS' for row in rows):
        sys.exit(1)


if __name__ == '__main__':
    main()
