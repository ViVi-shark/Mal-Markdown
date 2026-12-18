"""Standard-library structural audit (not a replacement for mypy/Ruff/radon)."""
import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
files = sorted((root/'src').rglob('*.py'))
modules = {'.'.join(p.relative_to(root/'src').with_suffix('').parts).removesuffix('.__init__'):p for p in files}
res = {'files':len(files),'physical_lines':0,'functions':[], 'unused_import_candidates':[], 'long_lines':[], 'naming_candidates':[], 'wildcard_imports':[], 'bare_except':[], 'mutable_defaults':[], 'type_ignores':[], 'import_cycles':[], 'assertions':[], 'compile_failures':[], 'top_level_private_candidates':[]}
refs=Counter(); edges={m:set() for m in modules}; private=[]
for p in files:
    s=p.read_text(encoding='utf-8'); rel=str(p.relative_to(root)); res['physical_lines']+=len(s.splitlines())
    try:
        tree=ast.parse(s,feature_version=(3,11));compile(s,str(p),'exec')
    except (SyntaxError,ValueError) as exc:
        res['compile_failures'].append([rel,str(exc)]); continue
    module='.'.join(p.relative_to(root/'src').with_suffix('').parts).removesuffix('.__init__')
    package=module if p.name=='__init__.py' else module.rpartition('.')[0]
    nodes=list(ast.walk(tree)); used={n.id for n in nodes if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
    for n in nodes:
        if isinstance(n,ast.Constant) and isinstance(n.value,str):
            used.update(re.findall(r'\b[A-Za-z_]\w*\b',n.value)) # conservative: forward annotations / __all__
        if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load):refs[n.id]+=1
        if isinstance(n,ast.Attribute):refs[n.attr]+=1
    for i,line in enumerate(s.splitlines(),1):
        if len(line)>79:res['long_lines'].append([rel,i,len(line)])
        if '# type: ignore' in line:res['type_ignores'].append([rel,i])
    for n in nodes:
        if isinstance(n,(ast.Import,ast.ImportFrom)):
            for a in n.names:
                name=a.asname or (a.name.split('.')[0] if isinstance(n,ast.Import) else a.name)
                if a.name=='*':res['wildcard_imports'].append([rel,n.lineno])
                elif name not in used and not (isinstance(n,ast.ImportFrom) and n.module=='__future__'):
                    res['unused_import_candidates'].append([rel,n.lineno,name])
            if isinstance(n,ast.Import): candidates=[a.name for a in n.names]
            else:
                base='.'.join(package.split('.')[:len(package.split('.'))-n.level+1]+([n.module] if n.module else [])) if n.level else (n.module or '')
                candidates=[base]+[base+'.'+a.name for a in n.names]
            for c in candidates:
                if c in modules and c!=module: edges[module].add(c)
        if isinstance(n,ast.ExceptHandler) and n.type is None:res['bare_except'].append([rel,n.lineno])
        if isinstance(n,ast.Assert):res['assertions'].append([rel,n.lineno])
    def metric(n):
        # Count branching within current function only. Base 1; decisions,
        # boolean short circuit, conditional expressions, comprehension loops/ifs.
        count=1
        def walk(q):
            nonlocal count
            if isinstance(q,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):return
            if isinstance(q,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.IfExp,ast.ExceptHandler)):count+=1
            elif isinstance(q,ast.BoolOp):count+=len(q.values)-1
            elif isinstance(q,ast.comprehension):count+=1+len(q.ifs)
            elif isinstance(q,ast.Match):count+=len(q.cases)
            for child in ast.iter_child_nodes(q):walk(child)
        for q in n.body:walk(q)
        return count
    def visit(n,parents=()):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
            args=[a for a in n.args.posonlyargs+n.args.args+n.args.kwonlyargs+[a for a in (n.args.vararg,n.args.kwarg) if a] if a.arg not in ('self','cls')]
            missing=[a.arg for a in args if a.annotation is None]
            public=not n.name.startswith('_') and not any(q.startswith('_') for q in parents)
            res['functions'].append({'file':rel,'line':n.lineno,'name':'.'.join((*parents,n.name)), 'cc':metric(n),'length':n.end_lineno-n.lineno+1,'missing_args':missing,'missing_return':n.returns is None,'public':public,'docstring':ast.get_docstring(n) is not None})
            if not re.fullmatch(r'[a-z_][a-z0-9_]*',n.name):res['naming_candidates'].append([rel,n.lineno,n.name])
            for default in n.args.defaults+[d for d in n.args.kw_defaults if d is not None]:
                if isinstance(default,(ast.List,ast.Dict,ast.Set)):res['mutable_defaults'].append([rel,n.lineno,n.name])
            if not parents and n.name.startswith('_') and not n.name.startswith('__'):private.append((rel,n.lineno,n.name))
            parents=(*parents,n.name)
        elif isinstance(n,ast.ClassDef):
            if not re.fullmatch(r'_?[A-Z][a-zA-Z0-9]*',n.name):res['naming_candidates'].append([rel,n.lineno,n.name])
            parents=(*parents,n.name)
        for ch in ast.iter_child_nodes(n):visit(ch,parents)
    visit(tree)
# Candidate dead private top-level functions; cross-module import aliases may hide use.
res['top_level_private_candidates']=[list(x) for x in private if not refs[x[2]]]
# Tarjan SCC
index={};low={}; stack=[]; active=set()
def strong(v):
    index[v]=low[v]=len(index);stack.append(v);active.add(v)
    for w in sorted(edges[v]):
        if w not in index:strong(w);low[v]=min(low[v],low[w])
        elif w in active:low[v]=min(low[v],index[w])
    if low[v]==index[v]:
        part=[]
        while True:
            w=stack.pop();active.remove(w);part.append(w)
            if w==v:break
        if len(part)>1:res['import_cycles'].append(sorted(part))
for v in sorted(edges):
    if v not in index:strong(v)
res['import_edges']=sum(map(len,edges.values()))
res['functions'].sort(key=lambda x:(-x['cc'],x['file'],x['line']))
print(json.dumps(res,indent=2,ensure_ascii=False))
