"""API/CLI audit for dev11. Run from the extracted project with PYTHONPATH=src.
No third-party dependencies. FAIL entries are retained; LIMIT is a known or
unspecified contract, not an assertion of CommonMark nonconformance.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import traceback
from typing import get_type_hints
from unittest.mock import Mock, patch

import mal_markdown as mm
from mal_markdown.parser import ParseContext
from mal_markdown.nodes import Document, Paragraph, Text, Link
from mal_markdown.cli import main as cli_main

CASES = json.loads(Path('tests/fixtures/commonmark/spec-0.31.2.json').read_text(encoding='utf-8'))
rows = []
arg = argparse.ArgumentParser(description=__doc__)
arg.add_argument('--output', default='api-cli-results.json')
arg.add_argument('--group', action='append', choices=(
    'api-fixtures', 'threaded-api', 'api-contract', 'cli-fixtures',
    'cli-contract', 'contract-fix', 'cli-fault-retest',
), help='run selected groups (default: all)')
opts = arg.parse_args()


def enabled(group):
    return not opts.group or group in opts.group

def check(group, name, fn):
    if not enabled(group):
        return
    try:
        detail = fn()
        rows.append(dict(group=group, name=name, status='PASS', detail=detail))
    except Exception as exc:
        rows.append(dict(group=group, name=name, status='FAIL', detail=repr(exc), traceback=traceback.format_exc()))

def raises(kind, fn):
    try: fn()
    except kind: return
    raise AssertionError(f'expected {kind.__name__}')

parser = mm.MarkdownParser()
block_parser = mm.BlockParser()
inline_parser = mm.InlineParser()
serializer = mm.JsonSerializer()
expected = [mm.parse(c['markdown']) for c in CASES]
expected_ast = [mm.parse_ast(c['markdown']) for c in CASES]
expected_blocks = [mm.parse_blocks(c['markdown']) for c in CASES]

def api_case(i):
    source = CASES[i]['markdown']
    doc = parser.parse(source)
    assert doc == expected_ast[i]
    assert block_parser.parse(source) == expected_blocks[i]
    data = serializer.to_dict(doc)
    assert data == expected[i]
    assert mm.parse(source) == data
    for indent in (None, 0, 2, 4):
        text = mm.parse_json(source, indent=indent)
        assert text == serializer.to_json(doc, indent=indent)
        assert not text.endswith('\n')
        assert json.loads(text.encode('utf-8')) == data
    data['contents'].clear()
    assert serializer.to_dict(doc) == expected[i]

for i,c in enumerate(CASES):
    check('api-fixtures', str(c['example']), lambda i=i: api_case(i))

def concurrent_case(task):
    i,round_no = task
    source = CASES[i]['markdown']
    doc = parser.parse(source)
    assert doc == expected_ast[i]
    assert block_parser.parse(source) == expected_blocks[i]
    assert serializer.to_dict(doc) == expected[i]
    ref = f'/thread-{i}-{round_no}'
    ctx = ParseContext()
    block_parser.parse(f'[r]: {ref}', context=ctx)
    assert inline_parser.parse('[r]', context=ctx) == (Link(destination=ref, contents=(Text('r'),)),)
    assert inline_parser.parse('[r]') == (Text('[r]'),)
    return task

tasks = [(i,r) for r in range(2) for i in range(len(CASES))]
with ThreadPoolExecutor(max_workers=8) as pool:
    futures = [pool.submit(concurrent_case,t) for t in tasks]
    for task,future in zip(tasks,futures):
        check('threaded-api', f'{task[0]+1}/{task[1]+1}', future.result)

def contexts():
    ctx = ParseContext()
    first = mm.parse_blocks('[r]: /first', context=ctx)
    second = mm.parse_blocks('[r]: /second\n[s]: /third', context=ctx)
    assert list(first.references) == ['r']
    assert first.references['r'].destination == '/first'
    assert second.references['r'].destination == '/first'
    assert second.references['s'].destination == '/third'
    raises(TypeError, lambda: first.references.__setitem__('z', None)) if hasattr(first.references,'__setitem__') else None
    try: first.references['z'] = None
    except TypeError: pass
    else: raise AssertionError('mutable snapshot')
    assert mm.parse_blocks('[r]').references == {}
check('api-contract','explicit context, first definition wins, immutable snapshot',contexts)

for fn in (mm.parse, mm.parse_ast, mm.parse_json, mm.parse_blocks, mm.parse_inlines, parser.parse, block_parser.parse, inline_parser.parse):
    for value in (None, b'x', 3, ['x']):
        check('api-contract',f'{fn.__qualname__} invalid source {type(value).__name__}',lambda fn=fn,value=value: raises(TypeError,lambda: fn(value)))
for fn in (mm.parse_json, lambda source, **kw: serializer.to_json(Document(),**kw)):
    for val,kind in ((False,TypeError),('2',TypeError),(1.5,TypeError),(-1,ValueError)):
        check('api-contract',f'{fn.__name__} invalid indent {val!r}',lambda fn=fn,val=val,kind=kind: raises(kind,lambda: fn('',indent=val)))
for name in mm.__all__:
    def exported(name=name):
        obj = getattr(mm,name)
        assert obj is getattr(mm,name)
        get_type_hints(obj)
    check('api-contract',f'public export {name}',exported)

# Actual CLI invocations from a different working directory; no shell expansion.
ENV = os.environ.copy()
ENV['PYTHONPATH'] = os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p)
ENV['PYTHONIOENCODING'] = 'ascii'
CMD = [sys.executable,'-m','mal_markdown']

def run(args, data=b'', cwd=None):
    return subprocess.run(CMD+list(map(str,args)),input=data,capture_output=True,cwd=cwd,env=ENV,timeout=15)

def success(p, output):
    assert p.returncode == 0, (p.returncode,p.stderr)
    assert p.stdout == output and not p.stderr, (p.stdout,p.stderr)

def failure(p, code):
    assert p.returncode == code and not p.stdout and p.stderr and b'Traceback' not in p.stderr, (p.returncode,p.stdout,p.stderr)

# One representative official case for each distinct spec section.
sections = {}
for c in CASES: sections.setdefault(c['section'],c)
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    for section,c in sections.items():
        s=c['markdown']; expected_bytes=(mm.parse_json(s)+'\n').encode()
        check('cli-fixtures',section,lambda s=s,expected_bytes=expected_bytes: success(run(['parse'],s.encode(),root),expected_bytes))
    s = '# 日本語😀\n\n[x](/path)\n'; data = s.encode(); out = (mm.parse_json(s)+'\n').encode()
    def paths():
        src=root/'入力 space.md'; dst=root/'出力 space.json'; src.write_bytes(data)
        success(run(['parse',src.name,'-o',dst.name,'--pretty'],cwd=root),b'')
        assert dst.read_bytes()==(mm.parse_json(s,indent=2)+'\n').encode()
    check('cli-contract','Unicode and spaces in relative filenames; pretty',paths)
    def same_file():
        f=root/'same.md'; f.write_bytes(data)
        success(run(['parse',f,'-o',f],cwd=root),b''); assert f.read_bytes()==out
    check('cli-contract','same input and output path',same_file)
    def dash_name():
        f=root/'-document.md'; f.write_bytes(data)
        success(run(['parse','--',f.name],cwd=root),out)
    check('cli-contract','filename beginning with hyphen after --',dash_name)
    def mode_preserved():
        f=root/'mode.json'; f.write_bytes(b'old'); f.chmod(0o640)
        success(run(['parse','-o',f],data,root),b'')
        assert f.read_bytes()==out and stat.S_IMODE(f.stat().st_mode)==0o640
    check('cli-contract','existing permission bits preserved',mode_preserved)
    def new_mode():
        f=root/'new.json'; success(run(['parse','-o',f],data,root),b'')
        assert stat.S_IMODE(f.stat().st_mode)==0o600
    check('cli-contract','new output mode 0600',new_mode)
    for dangling in (False,True):
        def symlink(dangling=dangling):
            target=root/f'target-{dangling}'; alias=root/f'alias-{dangling}'
            if not dangling: target.write_bytes(b'old')
            alias.symlink_to(target.name)
            success(run(['parse','-o',alias],data,root),b'')
            assert alias.is_symlink() and target.read_bytes()==out
        check('cli-contract',f'symlink output dangling={dangling}',symlink)
    def loop():
        f=root/'loop'; f.symlink_to(f.name)
        failure(run(['parse','-o',f],data,root),1); assert f.is_symlink()
    check('cli-contract','symlink loop error',loop)
    for val in (b'\xff',b'\xe3\x81',b'\xed\xa0\x80',b'\xc0\xaf',b'\xf4\x90\x80\x80'):
        def invalid(val=val):
            f=root/'keep.json'; f.write_bytes(b'KEEP')
            failure(run(['parse','-o',f],val,root),1); assert f.read_bytes()==b'KEEP'
        check('cli-contract',f'invalid UTF-8 {val.hex()}',invalid)
    for args in (['par'],['parse','--pre'],['parse','--out','a'],['parse','--pretty','extra','extra'],['render'],[]):
        check('cli-contract',f'invalid command {args}',lambda args=args: failure(run(args,data,root),2))
    for point in ('fsync','replace'):
        def injected(point=point):
            f=root/'injected.json'; f.write_bytes(b'KEEP'); source=root/'in.md'; source.write_bytes(data)
            stderr=io.StringIO()
            with patch(f'mal_markdown.cli.io.os.{point}',side_effect=OSError('injected')),redirect_stderr(stderr):
                assert cli_main(['parse',str(source),'-o',str(f)])==1
            assert f.read_bytes()==b'KEEP' and 'injected' in stderr.getvalue()
            assert not list(root.glob('.mal-markdown-*.tmp'))
        check('cli-contract',f'injected {point} failure',injected)
    def concurrent_writes():
        f=root/'race.json'; docs=[f'# document {i}\n'+'x'*65536 for i in range(8)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda d:run(['parse','-o',f],d.encode(),root),docs))
        for p in results: success(p,b'')
        assert f.read_bytes() in [(mm.parse_json(d)+'\n').encode() for d in docs]
        assert not list(root.glob('.mal-markdown-*.tmp'))
    check('cli-contract','concurrent independent process writes; final complete result',concurrent_writes)

# Recheck the three previously identified contract gaps.
def surrogate():
    for fn in (mm.parse, mm.parse_ast, mm.parse_json, mm.parse_blocks, mm.parse_inlines):
        raises(ValueError, lambda: fn('\ud800'))
    raises(ValueError, lambda: Text('\udfff'))
    raises(ValueError, lambda: Link(destination='/u', title='\ud800'))
    assert json.loads(mm.parse_json('日本語😀').encode('utf-8')) == mm.parse('日本語😀')
    return 'rejects surrogate code points at parse and AST construction boundaries'
check('contract-fix','API-001 Unicode scalar validation',surrogate)

def context_type():
    for s in ('','plain','[r]','[r]: /u'):
        for fn in (mm.parse_blocks,mm.parse_inlines):
            raises(TypeError,lambda: fn(s,context=object()))
    return 'consistent TypeError for invalid explicit context'
check('contract-fix','API-002 invalid explicit context type',context_type)

def embedded_pipe():
    stream = Mock()
    stream.buffer.write.side_effect = BrokenPipeError(32,'injected')
    stream.fileno.side_effect = io.UnsupportedOperation('fileno')
    stderr = io.StringIO()
    with patch('sys.stdout',stream), redirect_stderr(stderr), \
         patch('mal_markdown.cli.parse._read_source',return_value='x'), \
         patch('mal_markdown.cli.os.dup2') as dup2:
        assert cli_main(['parse']) == 1
    stream.fileno.assert_not_called()
    dup2.assert_not_called()
    assert 'injected' in stderr.getvalue()
    return 'returns 1, no host descriptor access or replacement'
check('contract-fix','CLI-001 embedded main with broken non-FD stdout',embedded_pipe)

# Reuse the previous CLI fault audit (does not rerun 70 stress cases).
from audits.robustness import cli_audit
if enabled('cli-fault-retest'):
    for r in cli_audit(15):
        rows.append(dict(group='cli-fault-retest',name=r['name'],status=r['result'],detail=r))

if __name__=='__main__':
    from collections import Counter
    for group in dict.fromkeys(r['group'] for r in rows):
        print(group,dict(Counter(r['status'] for r in rows if r['group']==group)))
    for r in rows:
        if r['status'] != 'PASS': print(r['group'],r['name'],r['status'],r['detail'])
    print('total',dict(Counter(r['status'] for r in rows)))
    Path(opts.output).write_text(json.dumps({'python':sys.version,'platform':sys.platform,'results':rows},ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    sys.exit(int(any(r['status']=='FAIL' for r in rows)))
