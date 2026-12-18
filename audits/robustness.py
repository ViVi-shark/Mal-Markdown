#!/usr/bin/env python3
"""POSIX isolated stress audit. Run from project root with PYTHONPATH=src:."""
import argparse, hashlib, json, os, resource, subprocess, sys, tempfile, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FAMILIES = {
 'quote': [100,300,500,1000,5000], 'list': [50,100,200,300,500,1000],
 'strong': [100,300,500,1000,5000], 'image': [100,300,500,1000,5000],
 'mixed': [50,100,200,300,1000], 'synthetic': [100,300,500,1000,5000],
 'brackets': [1000,10000,100000], 'failed_links': [1000,4000,16000],
 'unclosed_pi': [1000,10000,100000], 'unclosed_comment': [1000,10000,100000],
 'unmatched_emphasis': [1000,10000,100000], 'backticks': [100,300,1000],
 'refs': [1000,10000,50000], 'duplicate_refs': [1000,10000,50000],
 'tabs': [1000,100000,1000000], 'fence_eof': [1048576,10485760],
 'html_eof': [1048576,10485760], 'plain': [1048576,10485760],
 'paragraphs': [1000,10000,50000], 'wide_list': [1000,10000,50000],
}
DEEP = {'quote','list','strong','image','mixed','synthetic'}
LITERAL = {'brackets','failed_links','unclosed_pi','unclosed_comment','unmatched_emphasis','backticks'}

def source_for(f,n):
    if f=='quote': return '> '*n+'x\n'
    if f=='list': return '- '*n+'x\n'
    if f=='mixed': return '> - '*n+'x\n'
    if f=='strong': return 'p '+'*'*(2*n)+'x'+'*'*(2*n)
    if f=='image': return '!['*n+'x'+'](/u)'*n
    if f=='brackets': return 'p '+'['*n
    if f=='failed_links': return 'p '+'[x]('*n
    if f=='unclosed_pi': return 'p '+'<?'*n
    if f=='unclosed_comment': return 'p '+'<!--'*n
    if f=='unmatched_emphasis': return 'p '+'*a '*n+'end'
    if f=='backticks': return 'p '+' '.join('`'*k for k in range(1,n+1))
    if f=='refs': return ''.join(f'[r{i}]: /{i}\n' for i in range(n))+f'\n[r{n-1}]'
    if f=='duplicate_refs': return ''.join(f'[r]: /{i}\n' for i in range(n))+'\n[r]'
    if f=='tabs': return '\t'*n+'x\n'
    if f=='fence_eof': return '```\n'+'x'*n
    if f=='html_eof': return '<!--\n'+'x'*n
    if f=='plain': return 'x'*n
    if f=='paragraphs': return 'p\n\n'*n
    if f=='wide_list': return '- x\n'*n
    raise ValueError(f)

def emit(**row): print(json.dumps(row,ensure_ascii=True),flush=True)

def measure(stage, fn, check=lambda x:None):
    emit(stage=stage,status='START'); t=time.perf_counter()
    try:
        value=fn(); check(value)
    except Exception as e:
        emit(stage=stage,status='FAIL',error=type(e).__name__,detail=str(e),seconds=round(time.perf_counter()-t,6)); return None,False
    emit(stage=stage,status='PASS',seconds=round(time.perf_counter()-t,6)); return value,True

def depth(root):
    stack=[(root,0)]; m=0
    while stack:
        node,d=stack.pop(); m=max(m,d); stack.extend((c,d+1) for name in ('heading','contents') for c in getattr(node,name,()))
    return m

def compare(a,b):
    stack=[(a,b)]
    while stack:
        x,y=stack.pop(); assert type(x) is type(y)
        if isinstance(x,dict):
            assert x.keys()==y.keys(); stack.extend((x[k],y[k]) for k in x)
        elif isinstance(x,list):
            assert len(x)==len(y); stack.extend(zip(x,y))
        else: assert x==y

def assert_equal(a,b):
    assert a==b

def worker(f,n,memory,stream=False):
    resource.setrlimit(resource.RLIMIT_AS,(memory*1024**2,)*2)
    from mal_markdown import parse_blocks,parse_ast,JsonSerializer
    from mal_markdown.nodes import Document,BlockQuote,Paragraph,Text
    emit(stage='environment',status='INFO',recursion_limit=sys.getrecursionlimit())
    if f=='synthetic':
        node=Paragraph((Text('x'),))
        for _ in range(n): node=BlockQuote((node,))
        ast=Document((node,)); emit(stage='input',status='INFO',depth=depth(ast))
    else:
        s=source_for(f,n); emit(stage='input',status='INFO',chars=len(s),bytes=len(s.encode()))
        def blocks_check(d):
            if f=='refs': assert len(d.references)==n
            if f=='duplicate_refs': assert len(d.references)==1 and d.references['r'].destination=='/0'
            if f in ('quote','list','mixed'): assert depth(d)=={'quote':1,'list':2,'mixed':3}[f]*n+1
        raw,ok=measure('blocks',lambda:parse_blocks(s),blocks_check)
        if not ok: return
        del raw
        def ast_check(d):
            if f in ('quote','list','mixed','strong','image'): assert depth(d)=={'quote':1,'list':2,'mixed':3,'strong':1,'image':1}[f]*n+2
            if f in ('refs','duplicate_refs'): assert d.contents[0].contents[0].destination==('/0' if f=='duplicate_refs' else f'/{n-1}')
            if f=='fence_eof': assert d.contents[0].text=='x'*n+'\n'
            if f=='html_eof': assert d.contents[0].text in ('<!--\n'+'x'*n,'<!--\n'+'x'*n+'\n')
            if f=='tabs': assert d.contents[0].text=='\t'*(n-1)+'x\n'
            if f in LITERAL|{'plain'}: assert len(d.contents)==1 and len(d.contents[0].contents)==1 and isinstance(d.contents[0].contents[0],Text) and d.contents[0].contents[0].text==s
            if f=='paragraphs': assert len(d.contents)==n
            if f=='wide_list': assert len(d.contents)==1 and len(d.contents[0].contents)==n
        ast,ok=measure('ast',lambda:parse_ast(s),ast_check)
        if not ok: return
    def dict_check(data):
        # Independent iterative AST-to-dictionary shape and attribute check.
        from dataclasses import fields
        stack=[(ast,data)]
        while stack:
            node,obj=stack.pop()
            expected={} if isinstance(node,Document) else {'type':node.type}
            for field in fields(node):
                value=getattr(node,field.name)
                if field.name=='source' or value is None: continue
                if field.name in ('contents','heading'):
                    assert len(value)==len(obj[field.name])
                    stack.extend(zip(value,obj[field.name]))
                    expected[field.name]=obj[field.name]
                else: expected[field.name]=value
            assert obj.keys()==expected.keys()
            assert all(obj[k]==v for k,v in expected.items() if k not in ('contents','heading'))
    ser=JsonSerializer(); data,ok=measure('dict',lambda:ser.to_dict(ast),dict_check)
    if not ok: return
    from tests.json_reference import digest
    def check_digest(text, indent):
        # Chunk hashing avoids duplicating large pretty output in memory.
        actual = hashlib.sha256()
        for start in range(0, len(text), 1048576):
            actual.update(text[start:start+1048576].encode('utf-8'))
        assert actual.hexdigest() == digest(data, indent)
    if stream:
        from audits.streaming import Sink
        def dump_and_check(indent):
            sink = Sink()
            ser.dump(ast, sink, indent=indent)
            assert sink.hash.hexdigest() == digest(data, indent)
        measure('serializer_compact', lambda: dump_and_check(None))
        if f in DEEP:
            measure('serializer_pretty', lambda: dump_and_check(2))
    else:
        text,ok=measure('serializer_compact',lambda:ser.to_json(ast),
                        lambda x:check_digest(x,None) if f in DEEP else assert_equal(x,json.dumps(data,ensure_ascii=False,separators=(',',':'))))
        if ok and f not in DEEP:
            measure('json_roundtrip',lambda:json.loads(text.encode('utf-8')),lambda x:compare(x,data))
        del text
        if f in DEEP:
            pretty,pretty_ok=measure('serializer_pretty',lambda:ser.to_json(ast,indent=2),lambda x:check_digest(x,2))
            del pretty
    emit(stage='resource',status='INFO',peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

def run_case(case,timeout,memory,stream=False):
    f,n=case; t=time.perf_counter()
    cmd=[sys.executable,'-m','audits.robustness','--worker',f,str(n),'--memory',str(memory)]
    if stream: cmd.append('--stream')
    try:
        p=subprocess.run(cmd,capture_output=True,timeout=timeout); stdout,stderr,code=p.stdout,p.stderr,p.returncode
    except subprocess.TimeoutExpired as e: stdout,stderr,code=e.stdout or b'',e.stderr or b'','TIMEOUT'
    records=[json.loads(line) for line in stdout.decode().splitlines() if line]
    failures={r['stage']:r.get('error') for r in records if r['status']=='FAIL'}
    status=('TIMEOUT' if code=='TIMEOUT' else 'FAIL' if code or failures else
            'PASS' if any(r['stage']=='serializer_compact' and r['status']=='PASS' for r in records)
            and (f not in DEEP or any(r['stage']=='serializer_pretty' and r['status']=='PASS' for r in records)) else 'INCOMPLETE')
    return dict(family=f,n=n,result=status,returncode=code,elapsed=round(time.perf_counter()-t,3),records=records,stderr=stderr.decode(errors='replace'))

def cli_audit(timeout):
    cmd=[sys.executable,'-m','mal_markdown','parse']; rows=[]
    def run(name,args,data,expected,verify=lambda p:{},preexec=None):
        p=subprocess.run(cmd+args,input=data,capture_output=True,timeout=timeout,preexec_fn=preexec)
        d=verify(p); good=p.returncode==expected and (expected==0 or (not p.stdout and b'mal-markdown:' in p.stderr and b'Traceback' not in p.stderr)) and d.get('ok',True)
        rows.append(dict(name=name,result='PASS' if good else 'FAIL',returncode=p.returncode,stdout_bytes=len(p.stdout),stderr=p.stderr.decode(errors='replace'),**d))
    with tempfile.TemporaryDirectory() as t:
        output=Path(t)/'out.json'
        # Deep documents must now replace the destination successfully.
        from mal_markdown import parse
        from tests.json_reference import fragments
        for f in ('quote','list','strong'):
            source=source_for(f,3000 if f=='list' else 5000)
            expected=(''.join(fragments(parse(source)))+'\n').encode()
            output.write_bytes(b'KEEP')
            run(f+'_write',['-o',str(output)],source.encode(),0,lambda p:dict(ok=output.read_bytes()==expected))
        output.write_bytes(b'KEEP'); run('truncated_utf8',['-o',str(output)],b'valid\xe3\x81',1,lambda p:dict(ok=output.read_bytes()==b'KEEP'))
        run('input_directory',[t],None,1); run('output_directory',['-o',t],b'x',1)
        if Path('/dev/full').exists(): run('device_full',['-o','/dev/full'],b'x',1)
        output.write_bytes(b'K'*8192)
        def limit_file(): resource.setrlimit(resource.RLIMIT_FSIZE,(4096,4096))
        run('partial_write_existing_file',['-o',str(output)],b'x'*20000,1,lambda p:dict(ok=output.read_bytes()==b'K'*8192,remaining_bytes=output.stat().st_size),limit_file)
        assert not list(Path(t).glob('.mal-markdown-*.tmp'))
        run('large_fence_stdin',[],source_for('fence_eof',1048576).encode(),0,lambda p:dict(ok=json.loads(p.stdout)['contents'][0]['text']=='x'*1048576+'\n'))
    return rows

def main():
    p=argparse.ArgumentParser(); p.add_argument('--worker',nargs=2); p.add_argument('--stream',action='store_true'); p.add_argument('--memory',type=int,default=768); p.add_argument('--timeout',type=float,default=6); p.add_argument('--jobs',type=int,default=2); p.add_argument('--output',default='robustness-results.json'); a=p.parse_args()
    if a.worker: worker(a.worker[0],int(a.worker[1]),a.memory,a.stream); return
    cases=[(f,n) for f,ns in FAMILIES.items() for n in ns]; print(f'Python {sys.version.split()[0]} / {sys.platform}; {len(cases)} cases; deadline={a.timeout}s; address space={a.memory}MiB; jobs={a.jobs}',flush=True)
    rows=[]
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for r in pool.map(lambda c:run_case(c,a.timeout,a.memory,a.stream),cases):
            rows.append(r); print(r['family'],r['n'],r['result'],r['elapsed'],[(x['stage'],x.get('error')) for x in r['records'] if x['status']=='FAIL'], 'last='+str(r['records'][-1]) if r['result']=='TIMEOUT' else '',flush=True)
    cli=cli_audit(a.timeout)
    for r in cli: print('CLI',r,flush=True)
    Path(a.output).write_text(json.dumps(dict(python=sys.version,timeout=a.timeout,memory_MiB=a.memory,jobs=a.jobs,stream=a.stream,cases=rows,cli=cli),indent=2)+'\n',encoding='utf-8')
    print('Stress:',dict(Counter(r['result'] for r in rows)),'CLI:',dict(Counter(r['result'] for r in cli)),flush=True)
    sys.exit(int(any(r['result'] != 'PASS' for r in rows+cli)))
if __name__=='__main__': main()
