"""Independent CAP 7B finite-model proof checker (standard library only).
Does not import the producer, optimizer, historical solver, or call a solver.
Success establishes an abstract-model theorem, never permission to activate.
"""
import hashlib
import json
from pathlib import Path

MAX_BYTES = 64 * 1024 * 1024
MAX_NODES = 200_000

class Invalid(Exception): pass
class Limit(Exception): pass

def require(condition, reason):
    if not condition: raise Invalid(reason)

def integer(x, lo, hi, name):
    require(type(x) is int and lo <= x <= hi, name)
    return x

def fields(x, keys, name):
    require(type(x) is dict and set(x) == set(keys.split()), name)

def sequence(x, max_len, name):
    require(type(x) is list, name)
    if len(x)>max_len: raise Limit(name+' length')
    return x

def length(x,n,name):
    require(type(x) is list and len(x)==n,name)

def bitset(mask):return frozenset(j for j in range(mask.bit_length()) if (mask//(2**j))%2)
def encode(s):return sum(2**x for x in s)

def read_json(path, max_bytes=MAX_BYTES):
    """Strict external parser: duplicate keys, floats and nonstandard numbers are rejected."""
    def pairs(xs):
        d={}
        for k,v in xs:
            require(k not in d,'duplicate JSON key')
            d[k]=v
        return d
    def no_number(s):raise Invalid('non-integer JSON number')
    with Path(path).open('rb') as f:raw=f.read(max_bytes+1)
    if len(raw)>max_bytes:raise Limit('input bytes')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,parse_float=no_number,parse_constant=no_number)

def binding(i):
    return hashlib.sha256(json.dumps(i,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')).hexdigest()

class Work:
    def __init__(self,n):self.limit=n;self.used=0
    def add(self,k=1):
        self.used+=k
        if self.used>self.limit:raise Limit('checker work budget')

class Model:
    """Verifier representation: partitions as sets, independently refine cells."""
    def __init__(self,d,groups,rules,resources):
        self.d=d; self.groups=groups;self.rules=rules;self.resources=resources
    def cells(self,u):
        target=bitset(u)
        return tuple(sorted(encode(g.intersection(target)) for g in self.groups if g.intersection(target)))
    def witness(self,u,w,work):
        sequence(w,len(self.rules),'witness')
        require(all(type(j) is int and 0<=j<len(self.rules) for j in w),'rule index')
        require(len(set(w))==len(w),'duplicate prepared rule')
        work.add(1+len(w)*len(self.resources))
        require(all(sum(self.rules[j][1][a] for j in w)<=lim for a,lim in enumerate(self.resources)),'preparation resources')
        for c in self.cells(u):
            S=bitset(c);work.add(1+len(w))
            require(any(S.issubset(self.rules[j][0]) for j in w),'uncovered observation cell')

def partition(labels):
    return tuple(frozenset(j for j,l in enumerate(labels) if l==v) for v in sorted(set(labels)))

def parse_instance(i):
    fields(i,'schema name old base edits catalogue','instance fields')
    require(i['schema']=='CAP-7B-instance-1' and type(i['name']) is str and 0<len(i['name'])<=256,'instance schema/name')
    def parse_rule(r,d,a):
        length(r,a+1,'rule arity');integer(r[0],0,2**d-1,'rule support')
        return bitset(r[0]),(1,*[integer(v,0,10**9,'rule resource') for v in r[1:]])
    def parse_model(m):
        fields(m,'d obs rules cap budgets','model fields');d=integer(m['d'],1,16,'fault domain')
        length(m['obs'],d,'observation length');labels=[integer(v,0,10**9,'label') for v in m['obs']]
        b=[integer(v,0,10**9,'budget') for v in sequence(m['budgets'],4,'budgets')]
        cap=integer(m['cap'],0,10**9,'capacity')
        r=[parse_rule(x,d,len(b)) for x in sequence(m['rules'],128,'rules')]
        return Model(d,partition(labels),tuple(r),(cap,*b))
    old=parse_model(i['old']);base=parse_model(i['base']);d=old.d;a=len(base.resources)-1
    require(d==base.d and len(old.resources)==len(base.resources),'fixed fault/resource contract')
    catalogue=tuple(integer(c,0,2**d-1,'context mask') for c in sequence(i['catalogue'],20,'catalogue'))
    edits=[];cost=[]
    for e in sequence(i['edits'],24,'edits'):
        fields(e,'type value cost','edit fields');cost.append(integer(e['cost'],0,10**9,'edit cost'))
        t=e['type'];v=e['value']
        if t=='rule':v=parse_rule(v,d,a)
        elif t=='slot':v=integer(v,0,10**9,'slot increment')
        elif t=='budget':
            length(v,a,'budget increment arity');v=tuple(integer(x,0,10**9,'budget increment') for x in v)
        elif t=='probe':
            length(v,d,'probe arity');v=partition([integer(x,0,10**9,'probe label') for x in v])
        else:raise Invalid('nonmonotone/unsupported edit type')
        edits.append((t,v))
    require(len(base.rules)+sum(t=='rule' for t,v in edits)<=128,'expanded rule count')
    return old,base,catalogue,tuple(edits),tuple(cost)

def transform(base,edits,mask):
    groups=list(base.groups);rules=list(base.rules);res=list(base.resources)
    for k,(t,v) in enumerate(edits):
        if k not in bitset(mask):continue
        if t=='rule':rules.append(v)
        elif t=='slot':res[0]+=v
        elif t=='budget':
            for j,val in enumerate(v,1):res[j]+=val
        elif t=='probe':groups=[g & p for g in groups for p in v if g & p]
    return Model(base.d,tuple(groups),tuple(rules),tuple(res))

def check_negative(model,roots,raw_nodes,work):
    """Check a closed DAG of false states using local, universally quantified rules.
    No search for a witness and no trust in generator branch lists.
    """
    nodes=set()
    for row in sequence(raw_nodes,MAX_NODES,'negative nodes'):
        work.add();length(row,2,'negative node')
        cells=tuple(integer(v,1,2**model.d-1,'cell') for v in sequence(row[0],model.d,'cells'))
        require(cells and tuple(sorted(set(cells)))==cells,'false-state cells')
        seen=set()
        for c in cells:
            s=bitset(c);require(not seen.intersection(s),'overlapping cells');seen.update(s)
        length(row[1],len(model.resources),'remaining resource arity')
        rem=tuple(integer(v,0,lim,'remaining resource') for v,lim in zip(row[1],model.resources))
        key=(cells,rem);require(key not in nodes,'duplicate negative state');nodes.add(key)
    todo=[(model.cells(u),model.resources) for u in roots];visited=set()
    while todo:
        k=todo.pop()
        if k in visited:continue
        work.add();require(k in nodes,'missing negative state');visited.add(k)
        cells,rem=k; sets=tuple(bitset(c) for c in cells);pivot=sets[0]
        for support,price in model.rules:
            work.add(1+len(sets)+len(rem))
            if not pivot.issubset(support) or any(p>b for p,b in zip(price,rem)):continue
            child=tuple(c for c,S in zip(cells,sets) if not S.issubset(support))
            require(child,'negative proof has a feasible terminal branch')
            r=tuple(b-p for b,p in zip(rem,price));todo.append((child,r))
    require(visited==nodes,'unreachable negative proof node')
    return len(nodes)

def check_old(old,catalogue,section,work):
    fields(section,'positive negative cover nodes','old boundary')
    P={};N=set();maxmask=2**old.d-1
    for row in sequence(section['positive'],MAX_NODES,'old positives'):
        work.add();length(row,3,'old positive');p=integer(row[0],0,maxmask,'old maximum')
        require(p not in P,'duplicate old maximum');old.witness(p,row[1],work)
        ctx=sequence(row[2],len(catalogue),'attainability witness')
        require(all(type(j) is int and 0<=j<len(catalogue) for j in ctx) and len(ctx)==len(set(ctx)),'context indices')
        U=set()
        for j in ctx:U.update(bitset(catalogue[j]))
        require(encode(U)==p,'unattainable maximum');P[p]=True
    require(P,'empty positive boundary')
    for n in sequence(section['negative'],MAX_NODES,'old negatives'):
        n=integer(n,1,maxmask,'negative union');require(n not in N,'duplicate negative union');N.add(n)
    for p in P:
        work.add(len(P)+len(N))
        require(not any(p!=q and bitset(p)<=bitset(q) for q in P),'nonmaximal boundary entry')
        require(not any(bitset(n)<=bitset(p) for n in N),'inconsistent boundary')
    n_nodes=check_negative(old,N,section['nodes'],work)
    # Coverage is over choices of labelled contexts, not over arbitrary fault masks.
    # Duplicated/overlapping contexts and the empty catalogue are legal.
    stack=[(section['cover'],frozenset(),frozenset(range(len(catalogue))))];cover_nodes=0
    while stack:
        tree,lo,undecided=stack.pop();work.add(1+len(undecided));cover_nodes+=1
        require(type(tree) is list and tree and type(tree[0]) is str,'cover syntax')
        typ=tree[0]
        if typ=='p':
            length(tree,2,'positive leaf');p=integer(tree[1],0,maxmask,'positive leaf mask');require(p in P,'unknown positive leaf')
            hi=set(lo)
            for j in undecided:hi.update(bitset(catalogue[j]))
            require(hi<=bitset(p),'positive leaf fails interval containment')
        elif typ=='n':
            length(tree,2,'negative leaf');n=integer(tree[1],1,maxmask,'negative leaf mask')
            require(n in N and bitset(n)<=lo,'negative leaf fails interval containment')
        elif typ=='b':
            length(tree,4,'branch');j=integer(tree[1],0,len(catalogue)-1,'branch index')
            require(j in undecided,'repeated context branch');rest=undecided-{j}
            stack.append((tree[3],lo|bitset(catalogue[j]),rest));stack.append((tree[2],lo,rest))
        else:raise Invalid('unknown cover tag')
    return set(P),n_nodes,cover_nodes

def minimise(C):
    s=set(C)
    return tuple(sorted(c for c in s if not any(d!=c and bitset(d)<=bitset(c) for d in s)))

def check_master(raw,C,cost,opt,work):
    require(type(raw) is dict and 'type' in raw,'master proof');typ=raw['type'];full=2**len(cost)-1
    if typ=='empty_cut':
        fields(raw,'type','empty cut proof');require(opt is None and 0 in C,'no empty cut');return 0
    require(opt is not None and 0 not in C,'finite master contradiction')
    if typ=='packing':
        fields(raw,'type weights','packing fields');length(raw['weights'],len(C),'packing weights')
        weights=[integer(x,0,sum(cost),'packing weight') for x in raw['weights']]
        for j,w in enumerate(cost):
            work.add(1+len(C));require(sum(v for c,v in zip(C,weights) if j in bitset(c))<=w,'dual packing overdraw')
        require(sum(weights)==opt,'packing does not prove optimum');return 0
    require(typ=='dag','unknown master proof type');fields(raw,'type nodes','DAG fields')
    nodes={}
    for row in sequence(raw['nodes'],MAX_NODES,'master nodes'):
        work.add();length(row,3,'master node');cs=tuple(integer(v,0,full,'residual cut') for v in sequence(row[0],len(C),'residual cut set'))
        require(tuple(sorted(set(cs)))==cs,'noncanonical residual cuts')
        val=row[1];pivot=row[2]
        if val is not None:integer(val,0,sum(cost),'master value')
        if pivot is not None:integer(pivot,1,full,'master pivot')
        require(cs not in nodes,'duplicate master state');nodes[cs]=(val,pivot)
    work.add(len(C)**2+1);root=minimise(C);todo=[root];visited=set()
    require(root in nodes and nodes[root][0]==opt,'master root bound')
    while todo:
        cs=todo.pop()
        if cs in visited:continue
        work.add();require(cs in nodes,'missing master node');visited.add(cs);val,pivot=nodes[cs]
        if not cs:require(val==0 and pivot is None,'empty residual cost');continue
        if 0 in cs:require(val is None and pivot is None,'empty residual cut');continue
        require(pivot in cs,'pivot not in residual cuts');values=[]
        for j in bitset(pivot):
            work.add(1+len(cs));child=tuple(c for c in cs if j not in bitset(c))
            require(child in nodes,'missing master branch');cv=nodes[child][0]
            if cv is not None:values.append(cv+cost[j])
            todo.append(child)
        require(val==(min(values) if values else None),'incorrect master recurrence')
    require(visited==set(nodes),'unreachable master proof node')
    return len(nodes)

def verify(i,c,max_work=20_000_000):
    work=Work(integer(max_work,1,200_000_000,'max_work'))
    old,base,cat,edits,cost=parse_instance(i);full=2**len(edits)-1;maxmask=2**old.d-1
    fields(c,'schema binding old cuts patch_negative status mask cost positive master','certificate fields')
    require(c['schema']=='CAP-7B-proof-1' and type(c['binding']) is str and c['binding']==binding(i),'instance binding')
    P,oldnodes,covernodes=check_old(old,cat,c['old'],work)
    roots={};cuts=[]
    for cut in sequence(c['cuts'],MAX_NODES,'cuts'):
        work.add();fields(cut,'anchor b y','cut fields')
        p=integer(cut['anchor'],0,maxmask,'cut anchor');b=integer(cut['b'],1,maxmask,'obstruction');y=integer(cut['y'],0,full,'failed edit set')
        require(p in P and bitset(b)<=bitset(p),'obstruction not anchored in old boundary')
        roots.setdefault(y,set()).add(b);cuts.append(full^y)
    require(len(set(cuts))==len(cuts),'duplicate cuts')
    groups={};patchnodes=0
    for row in sequence(c['patch_negative'],len(roots),'patch proof groups'):
        length(row,2,'patch group');y=integer(row[0],0,full,'proof patch mask');require(y in roots and y not in groups,'wrong patch proof scope');groups[y]=True
        patchnodes+=check_negative(transform(base,edits,y),roots[y],row[1],work)
    require(set(groups)==set(roots),'missing patch proof group')
    status=c['status']; require(status in ('OPTIMAL','IMPOSSIBLE'),'status')
    if status=='IMPOSSIBLE':
        require(c['mask'] is None and c['cost'] is None and c['positive']==[],'impossible result carries solution');opt=None
    else:
        mask=integer(c['mask'],0,full,'solution mask');opt=integer(c['cost'],0,sum(cost),'objective')
        require(sum(cost[j] for j in bitset(mask))==opt,'objective mismatch');work.add(len(cuts)+1)
        require(all(bitset(mask)&bitset(C) for C in cuts),'solution violates certified cut')
        m=transform(base,edits,mask);observed=set()
        for row in sequence(c['positive'],len(P),'new witnesses'):
            work.add();length(row,2,'new positive');u=integer(row[0],0,maxmask,'new union');require(u in P and u not in observed,'wrong/duplicate positive obligation');observed.add(u);m.witness(u,row[1],work)
        require(observed==P,'missing new positive obligations')
    master_nodes=check_master(c['master'],cuts,cost,opt,work)
    return {'status':'VERIFIED_'+status,'cost':opt,'old_maxima':len(P),'old_negative_nodes':oldnodes,'coverage_nodes':covernodes,'patch_negative_nodes':patchnodes,'master_nodes':master_nodes,'work_units':work.used}

def outcome(i,c,max_work=20_000_000):
    try:return verify(i,c,max_work)
    except Limit as e:return {'status':'UNKNOWN','reason':str(e)}
    except (Invalid,ValueError,TypeError,KeyError,IndexError,OverflowError) as e:return {'status':'REJECTED','reason':str(e)}
    except (RecursionError,MemoryError) as e:return {'status':'UNKNOWN','reason':type(e).__name__}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('instance');p.add_argument('certificate');p.add_argument('--max-work',type=int,default=20_000_000);p.add_argument('--max-bytes',type=int,default=MAX_BYTES);a=p.parse_args()
    try:
        max_bytes=integer(a.max_bytes,1,MAX_BYTES,'max_bytes')
        i=read_json(a.instance,max_bytes);c=read_json(a.certificate,max_bytes);result=outcome(i,c,a.max_work)
    except (OSError,Limit,RecursionError,MemoryError) as e:result={'status':'UNKNOWN','reason':type(e).__name__+': '+str(e)}
    except (Invalid,ValueError,UnicodeError) as e:result={'status':'REJECTED','reason':str(e)}
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(0 if result['status'].startswith('VERIFIED_') else 3 if result['status']=='UNKNOWN' else 2)
