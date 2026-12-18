#!/usr/bin/env python3
"""Reproducible property audit. Run from stage-6 project with PYTHONPATH=src.
Standard library only; POSIX signal watchdog. No production changes.
"""
import argparse
from collections import Counter
from dataclasses import fields
import json
from pathlib import Path
import platform
import random
import signal
import string
import sys
import time
import traceback
from mal_markdown import MarkdownParser, JsonSerializer, parse, parse_json
from mal_markdown.nodes import LinkDefinition, FootnoteDefinition, BlockNode, InlineNode, ListItem, Document, Text, Link, ListBlock

GROUPS = ('unicode', 'symbols', 'whitespace', 'mutation', 'incomplete', 'grammar')
TOKENS = ['*','**','***','_','__','![','[',']','(',')','`','``','```','~','~~~','#','>','-','+','1.','0)','9999999999.','&amp;','&#0;','&#42;','\\','\\*','<a>','</a>','<!--','-->','<x:y>','<https://example.org>',':','"',"'",'a','é','日','🙂',' ','  ','\t','\n','\r','\r\n','\x00','\ufeff','\u00a0']
ALPHABET = string.ascii_letters+string.digits+string.punctuation+' \t\r\n\x00\x01\x7f\x85\u00a0\u2028\u2029\u200d\u0301\ufeff日本語é🙂'

def require(condition, message):
    if not condition: raise AssertionError(message)
def node(kind, **kw): return dict(type=kind, **kw)
def text(s): return node('text',text=s)
def paragraph(*children): return node('paragraph',contents=list(children))
def document(*blocks): return {'type':'root','contents':list(blocks)}
def flatten_outline(blocks):
    result = []
    for block in blocks:
        if block['type'] == 'section':
            result.append(node('heading', level=block['level'], contents=block['heading']))
            result.extend(flatten_outline(block['contents']))
        else:
            result.append(block)
    return result

def normalized(s): return s.removeprefix('\ufeff').replace('\r\n','\n').replace('\r','\n').replace('\0','\ufffd')

def grammar(r):
    """Construct input and independent expected tree from controlled grammar."""
    w='v'+''.join(r.choices('abcxyz012日本é',k=r.randint(1,18)))+'z'; k=r.randrange(9)
    if k==0:
        n=r.randint(1,6); return '#'*n+' '+w,document(node('section',level=n,heading=[text(w)],contents=[]))
    if k==1:
        m=r.choice('*_'); n=r.randint(1,12); inner=text(w)
        for _ in range(n//2): inner=node('strong_emphasis',contents=[inner])
        if n%2: inner=node('emphasis',contents=[inner])
        return m*n+w+m*n,document(paragraph(inner))
    if k==2:
        n=r.randint(1,8); m='`'*n; body=w+('`'*(n-1) if n>1 else ' ')+'q'
        return 'prefix '+m+' '+body+' '+m,document(paragraph(text('prefix '),node('code_span',text=body)))
    if k==3:
        title=r.choice([None,'','title & value']); suffix='' if title is None else ' "'+title.replace('&','&amp;')+'"'; dest='/'+str(r.randrange(100000))
        link=node('link',destination=dest,contents=[text(w)])
        if title is not None: link['title']=title
        s=f'[{w}][Label]\n\n[label]: {dest}{suffix}' if r.choice([True,False]) else f'[{w}]({dest}{suffix})'
        expected=document(paragraph(link))
        if '\n\n[label]:' in s:
            definition=node('link_definition', label='label', destination=dest)
            if title is not None: definition['title']=title
            expected['link_definitions']=[definition]
        return s,expected
    if k==4:
        dest='/'+str(r.randrange(100000))+'.png'; return f'![A **{w}**]({dest})',document(paragraph(node('image',destination=dest,contents=[text('A '),node('strong_emphasis',contents=[text(w)])])))
    if k==5:
        n=r.randint(1,12); inner=paragraph(text(w))
        for _ in range(n): inner=node('block_quote',contents=[inner])
        return '> '*n+w,document(inner)
    if k==6:
        count=r.randint(1,5); start=r.randrange(100); ordered=r.choice([True,False]); tight=count==1 or r.choice([True,False]); mark=r.choice('.)') if ordered else r.choice('-+*')
        lines=[(str(start+i)+mark if ordered else mark)+' '+w+str(i) for i in range(count)]
        result=node('list',ordered=ordered,tight=tight,contents=[node('list_item',contents=[paragraph(text(w+str(i)))]) for i in range(count)])
        if ordered: result['start']=start
        return ('\n' if tight else '\n\n').join(lines),document(result)
    if k==7:
        m=r.choice(['`','~'])*r.randint(3,9); body=w+' * &amp; [x] \t'
        return m+' lang\n'+body+'\n'+m,document(node('code_block',text=body+'\n',info='lang'))
    literal=''.join(r.choices('*_[]()&#!<>`~|',k=r.randint(1,30)))
    return w+' '+''.join('\\'+c for c in literal),document(paragraph(text(w+' '+literal)))

def generate(group,r,official):
    if group=='grammar': return grammar(r)
    if group=='unicode':
        chars=[]
        for _ in range(r.randrange(180)):
            if r.random()<.2:
                cp=r.randrange(0x110000-0x800); chars.append(chr(cp+0x800 if cp>=0xd800 else cp))
            else: chars.append(r.choice(ALPHABET))
        return ''.join(chars),None
    if group=='symbols': return ''.join(r.choices(TOKENS,k=r.randint(0,100))),None
    if group=='whitespace': return ''.join(r.choice(['',' ','  ','   ','    ','\t',' \t','\t '])+r.choice(TOKENS)+r.choice(['',' ','  ','\t','\r','\n','\r\n','\n\n']) for _ in range(r.randint(1,35))),None
    if group=='mutation':
        s=r.choice(official)
        for _ in range(r.randint(1,6)):
            a=r.randrange(len(s)+1); b=min(len(s),a+r.randrange(12)); op=r.randrange(5)
            if op==0: s=s[:a]+s[b:]
            elif op==1: s=s[:a]+r.choice(TOKENS)+s[a:]
            elif op==2: s=s[:a]+r.choice(TOKENS)+s[b:]
            elif op==3: s=s[:a]+s[a:b]*r.randint(2,5)+s[b:]
            else: s=s[:a]+'\n'+s[a:]
        return s,None
    s,_=grammar(r)
    if r.random()<.5: s=r.choice(official)
    if r.random()<.5: s=r.choice(['[','![','<','<!--','```\n','> ','- ','*','_'])+s
    return s[:r.randrange(len(s)+1)],None

class Audit:
    def __init__(self,schema):
        self.schema=schema; self.parser=MarkdownParser(); self.serializer=JsonSerializer()
    def ast(self,doc,source):
        require(type(doc) is Document,'document root'); stack=[(doc,None,False,frozenset())]; size=len(normalized(source))
        while stack:
            obj,parent,in_link,ancestors=stack.pop(); require(id(obj) not in ancestors,'AST cycle'); require(obj.__dataclass_params__.frozen,'AST mutability')
            kind=getattr(obj,'type','document'); definition=self.schema if kind=='root' else self.schema['$defs'][kind]; span=getattr(obj,'source',None)
            if isinstance(obj,(BlockNode,ListItem)):
                require(span is not None and 0<=span.start<=span.end<=size,'source range'); require(parent is None or parent.start<=span.start<=span.end<=parent.end,'source containment')
            elif isinstance(obj,InlineNode): require(span is None,'inline span contract')
            if isinstance(obj,Text): require(bool(obj.text),'empty Text')
            if isinstance(obj,Link): require(not in_link,'nested Link'); in_link=True
            if isinstance(obj,ListBlock):
                require(bool(obj.contents) and type(obj.ordered) is bool and type(obj.tight) is bool,'list attributes'); require((type(obj.start) is int and 0<=obj.start<=999999999) if obj.ordered else obj.start is None,'list start')
            for name in ('heading','contents','footnotes','link_definitions'):
                children=getattr(obj,name,None)
                if children is None: continue
                require(type(children) is tuple,'child tuple'); target=definition['properties'][name]['items']['$ref'].split('/')[-1]; expected={'block':BlockNode,'inline':InlineNode,'list_item':ListItem,'footnote_definition':FootnoteDefinition,'link_definition':LinkDefinition}[target]
                require(all(isinstance(c,expected) for c in children),'AST child type'); require(not any(isinstance(a,Text) and isinstance(b,Text) for a,b in zip(children,children[1:])),'adjacent Text'); stack.extend((c,span or parent,in_link,ancestors|{id(obj)}) for c in children)
    @staticmethod
    def expected_json(obj):
        out={'type':obj.type} if hasattr(obj,'type') else {}
        for f in fields(obj):
            if f.name=='source' or (f.name in ('footnotes','link_definitions') and not getattr(obj,f.name)): continue
            v=getattr(obj,f.name)
            if v is not None: out[f.name]=[Audit.expected_json(x) for x in v] if f.name in ('contents','heading','footnotes','link_definitions') else v
        return out
    def run(self,source,expected,variant):
        ast=self.parser.parse(source); self.ast(ast,source); actual=self.serializer.to_dict(ast)
        require(actual==self.expected_json(ast),'AST/JSON projection')
        if expected is not None: require(actual==expected,'semantic oracle')
        compact=self.serializer.to_json(ast); pretty=self.serializer.to_json(ast,indent=2)
        require(json.loads(compact.encode('utf-8'))==actual==json.loads(pretty.encode('utf-8')),'JSON/UTF8/indent roundtrip')
        require(parse(source)==actual and parse_json(source)==compact,'fresh API determinism')
        self.parser.parse('[label]: /prior\n\n[ref]: /prior\n\n[label]'); require(self.serializer.to_dict(self.parser.parse(source))==actual,'reused parser isolation')
        base=normalized(source)
        alternate=base.replace('\n','\r\n') if variant==0 else base.replace('\n','\r') if variant==1 else base
        if variant==2 or alternate.startswith('\ufeff'): alternate='\ufeff'+alternate
        require(parse(alternate)==actual,'newline/BOM/NUL normalization property')
        if base and '\t' not in base and not base.startswith('\ufeff'):
            lines=base.split('\n')
            if lines[-1]=='': lines.pop()
            wrapped='\n'.join('> '+line for line in lines)+ ('\n' if base.endswith('\n') else '')
            quoted=document(node('block_quote',contents=flatten_outline(actual['contents'])))
            if 'link_definitions' in actual: quoted['link_definitions']=actual['link_definitions']
            require(parse(wrapped)==quoted,'explicit quote wrapping property')

def watchdog(signum,frame): raise TimeoutError('case exceeded watchdog')
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--seed',type=int,default=20261217); ap.add_argument('--per-group',type=int,default=2000); ap.add_argument('--timeout',type=float,default=1.0); ap.add_argument('--output',type=Path,default=Path('fuzz-failures.json')); args=ap.parse_args()
    if args.per_group<1 or args.timeout<=0: ap.error('positive per-group and timeout required')
    if not hasattr(signal,'setitimer'): ap.error('POSIX setitimer required')
    root=Path.cwd(); cases=json.loads((root/'tests/fixtures/commonmark/spec-0.31.2.json').read_text()); official=[c['markdown'] for c in cases]; official_set=set(official); schema=json.loads((root/'docs/json_schema.json').read_text()); audit=Audit(schema); signal.signal(signal.SIGALRM,watchdog)
    failures=[]; seen=set(); duplicates=exact_official=quote_count=semantic_count=max_len=0; start=time.perf_counter(); max_elapsed=0.
    print('Python:',sys.version.split()[0],platform.platform(),flush=True); print('seed:',args.seed,'per group:',args.per_group,'watchdog seconds:',args.timeout,'official fixtures:',len(cases),flush=True)
    for idx,group in enumerate(GROUPS):
        r=random.Random(args.seed+idx); passed=0; counter=Counter(); group_start=time.perf_counter()
        for i in range(args.per_group):
            source,expected=generate(group,r,official); variant=r.randrange(3); duplicates+=source in seen; seen.add(source); exact_official+=source in official_set; semantic_count+=expected is not None; base=normalized(source); quote_count+=bool(base and '\t' not in base and not base.startswith('\ufeff')); max_len=max(max_len,len(source)); t=time.perf_counter()
            try:
                signal.setitimer(signal.ITIMER_REAL,args.timeout); audit.run(source,expected,variant); passed+=1
            except Exception as exc:
                error=type(exc).__name__+': '+str(exc); counter[error]+=1; failures.append(dict(group=group,index=i,seed=args.seed+idx,source=source,expected=expected,variant=variant,error=error,traceback=traceback.format_exc())); audit=Audit(schema)
            finally:
                signal.setitimer(signal.ITIMER_REAL,0); max_elapsed=max(max_elapsed,time.perf_counter()-t)
        print(f'{group}: {passed}/{args.per_group} in {time.perf_counter()-group_start:.3f}s; failures={dict(counter)}',flush=True)
    total=args.per_group*len(GROUPS); args.output.write_text(json.dumps(failures,ensure_ascii=True,indent=2)+'\n',encoding='utf-8'); print('total:',total-len(failures),'/',total,'unique:',len(seen),'duplicate executions:',duplicates,'exact official input executions:',exact_official,flush=True); print('semantic oracle scheduled:',semantic_count,'quote property scheduled:',quote_count,'max input codepoints:',max_len,'max case seconds:',round(max_elapsed,6),'elapsed:',round(time.perf_counter()-start,3),flush=True); print('failures:',len(failures),'saved:',args.output,flush=True); return bool(failures)
if __name__=='__main__': sys.exit(main())
