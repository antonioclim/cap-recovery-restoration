"""CAP 7B: finite monotone compensation proof producer. No activation.
Only the separate checker is authoritative for acceptance. Python stdlib.
"""
from collections import defaultdict
from functools import lru_cache
import hashlib, json

class Limit(Exception): pass

def need(ok, msg):
    if not ok: raise ValueError(msg)

def indices(mask):
    while mask:
        bit=mask & -mask; yield bit.bit_length()-1; mask ^= bit

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')).hexdigest()

def validate(i):
    def integer(x,hi=10**9): return type(x) is int and 0<=x<=hi
    need(type(i) is dict and set(i)=={'schema','name','old','base','edits','catalogue'},'instance fields')
    need(i['schema']=='CAP-7B-instance-1' and type(i['name']) is str and 0<len(i['name'])<=256,'identity')
    def model(m):
        need(type(m) is dict and set(m)=={'d','obs','rules','cap','budgets'},'model fields')
        d=m['d']; need(integer(d,16) and d>0,'fault count')
        need(type(m['obs']) is list and len(m['obs'])==d and all(integer(x) for x in m['obs']),'obs')
        need(type(m['budgets']) is list and len(m['budgets'])<=4 and all(integer(x) for x in m['budgets']),'budgets')
        need(integer(m['cap']) and type(m['rules']) is list and len(m['rules'])<=128,'cap/rules')
        for r in m['rules']: rule(r,d,len(m['budgets']))
    def rule(r,d,a):
        need(type(r) is list and len(r)==a+1 and integer(r[0],(1<<d)-1) and all(integer(x) for x in r[1:]),'rule')
    model(i['old']);model(i['base']);d=i['old']['d'];a=len(i['base']['budgets'])
    need(i['base']['d']==d and len(i['old']['budgets'])==a,'contract mismatch')
    need(type(i['catalogue']) is list and len(i['catalogue'])<=20 and all(integer(x,(1<<d)-1) for x in i['catalogue']),'catalogue')
    need(type(i['edits']) is list and len(i['edits'])<=24,'edits')
    for e in i['edits']:
        need(type(e) is dict and set(e)=={'type','value','cost'} and integer(e['cost']),'edit fields')
        v=e['value'];t=e['type']
        if t=='rule':rule(v,d,a)
        elif t=='slot':need(integer(v),'slot')
        elif t in ('probe','budget'):need(type(v) is list and len(v)==(d if t=='probe' else a) and all(integer(x) for x in v),'vector')
        else:raise ValueError('unsupported edit')
    need(len(i['base']['rules'])+sum(e['type']=='rule' for e in i['edits'])<=128,'expanded rule count')

class Meter:
    def __init__(self,limit):self.n=0;self.limit=limit
    def tick(self,n=1):
        self.n+=n
        if self.n>self.limit:raise Limit('producer work limit')

class Solver:
    """Decision recurrence over residual observation blocks and remaining resources."""
    def __init__(self,model,meter):
        self.m=model; self.meter=meter
        self.rules=tuple((r[0],(1,*r[1:])) for r in model['rules'])
        self.initial=(model['cap'],*model['budgets'])
        self.dec=lru_cache(None)(self._dec)
    def root(self,u):
        blocks=defaultdict(int)
        for f in indices(u):blocks[self.m['obs'][f]] |= 1<<f
        return tuple(sorted(blocks.values())),self.initial
    def children(self,cells,rem):
        pivot=cells[0]
        for j,(support,price) in enumerate(self.rules):
            self.meter.tick()
            if pivot&support==pivot and all(c<=b for c,b in zip(price,rem)):
                yield j,tuple(c for c in cells if c&support!=c),tuple(b-c for b,c in zip(rem,price))
    def _dec(self,cells,rem):
        self.meter.tick()
        if not cells:return ()
        for j,cc,rr in self.children(cells,rem):
            w=self.dec(cc,rr)
            if w is not None:return (j,*w)
        return None
    def solve(self,u):return self.dec(*self.root(u))
    def negative(self,u,states):
        def visit(cells,rem):
            k=(cells,rem)
            if k in states:return
            need(cells and self.dec(cells,rem) is None,'invalid negative root')
            self.meter.tick();states.add(k)
            for _,cc,rr in self.children(cells,rem):visit(cc,rr)
        visit(*self.root(u))

def patched(i,mask):
    b=i['base'];labels=[(x,) for x in b['obs']];rules=[list(r) for r in b['rules']];cap=b['cap'];bud=b['budgets'][:]
    for j in indices(mask):
        e=i['edits'][j];t=e['type'];v=e['value']
        if t=='rule':rules.append(v[:])
        elif t=='slot':cap+=v
        elif t=='probe':labels=[x+(v[f],) for f,x in enumerate(labels)]
        elif t=='budget':bud=[x+y for x,y in zip(bud,v)]
    return dict(d=b['d'],obs=labels,rules=rules,cap=cap,budgets=bud)

def antichain(xs,maximum,meter):
    order=sorted(xs,key=lambda x:(( -1 if maximum else 1)*x.bit_count(),x));out=[]
    for u in order:
        meter.tick(1+len(out))
        if not any((u&v==u) if maximum else (u&v==v) for v in out):out.append(u)
    return sorted(out)

def closure(cat,meter):
    reached={0:()}
    for j,c in enumerate(cat):
        for u,w in list(reached.items()):
            meter.tick();reached.setdefault(u|c,(*w,j))
    return reached

def cover_tree(cat,P,N,meter):
    suffix=[0]*(len(cat)+1)
    for j in reversed(range(len(cat))):suffix[j]=suffix[j+1]|cat[j]
    def visit(j,lo):
        meter.tick(1+len(P)+len(N));hi=lo|suffix[j]
        for p in P:
            if hi&p==hi:return ['p',p]
        for n in N:
            if lo&n==n:return ['n',n]
        need(j<len(cat),'boundary incomplete')
        return ['b',j,visit(j+1,lo),visit(j+1,lo|cat[j])]
    return visit(0,0)

def minimal_cuts(cuts):
    out=[]
    for c in sorted(set(cuts),key=lambda x:(x.bit_count(),x)):
        if not any(c&d==d for d in out):out.append(c)
    return tuple(sorted(out))

class Master:
    def __init__(self,cost,meter):
        self.cost=cost;self.meter=meter;self.rec=lru_cache(None)(self._rec)
    def _rec(self,C):
        self.meter.tick()
        if not C:return (0,0)
        if 0 in C:return (None,None)
        p=min(C,key=lambda x:(x.bit_count(),x));best=(None,None)
        for j in indices(p):
            self.meter.tick(1+len(C));b=1<<j
            val,mask=self.rec(tuple(c for c in C if not c&b))
            if val is not None:
                q=(val+self.cost[j],mask|b)
                if best[0] is None or q<best:best=q
        return best
    def proof(self,cuts,opt):
        C=minimal_cuts(cuts)
        if opt is None:
            need(0 in C,'impossible without empty cut');return {'type':'empty_cut'}
        # Compact integer dual packing: a cut receives weight only while every
        # incident edit has sufficient unused cost. No numerical solver involved.
        residual=self.cost[:];w=[0]*len(cuts)
        for k in sorted(range(len(cuts)),key=lambda j:(cuts[j].bit_count(),cuts[j])):
            js=list(indices(cuts[k]));v=min((residual[j] for j in js),default=0)
            w[k]=v
            for j in js:residual[j]-=v
        if sum(w)==opt:return {'type':'packing','weights':w}
        states={}
        def visit(C):
            if C in states:return
            value,_=self.rec(C)
            p=min(C,key=lambda x:(x.bit_count(),x)) if C and 0 not in C else None
            states[C]=[list(C),value,p]
            if p is not None:
                for j in indices(p):visit(tuple(c for c in C if not c&(1<<j)))
        visit(C)
        return {'type':'dag','nodes':[states[k] for k in sorted(states)]}

def produce(i,limit=20_000_000,shrink=True):
    validate(i);meter=Meter(limit);old=Solver(i['old'],meter)
    A=closure(i['catalogue'],meter);pos={};neg=[]
    for u in sorted(A):
        w=old.solve(u)
        if w is None:neg.append(u)
        else:pos[u]=w
    P=antichain(pos,True,meter);N=antichain(neg,False,meter)
    oldproof=set()
    for u in N:old.negative(u,oldproof)
    tree=cover_tree(i['catalogue'],P,N,meter)
    E=i['edits'];full=(1<<len(E))-1;cost=[e['cost'] for e in E]
    cache={}
    def solver(x):
        if x not in cache:cache[x]=Solver(patched(i,x),meter)
        return cache[x]
    cuts=[];negative={};master=Master(cost,meter);calls=0
    def query(x,u):
        nonlocal calls
        calls+=1;meter.tick();return solver(x).solve(u)
    while True:
        C=[full^c['y'] for c in cuts];opt,x=master.rec(minimal_cuts(C))
        if x is None:status='IMPOSSIBLE';positive=[];break
        failed=None;positive=[]
        for p in P:
            w=query(x,p)
            if w is None:failed=p;break
            positive.append([p,sorted(w)])
        if failed is None:status='OPTIMAL';break
        y=x
        for j in range(len(E)):
            if not y&(1<<j) and query(y|(1<<j),failed) is None:y|=1<<j
        b=failed
        if shrink:
            for j in indices(failed):
                if query(y,b^(1<<j)) is None:b^=1<<j
        # Count proof states for comparison only; never certify maximality by trusting counts.
        solver(y).negative(b,negative.setdefault(y,set()))
        cuts.append({'anchor':failed,'b':b,'y':y})
    def serial(s):return [[list(c),list(r)] for c,r in sorted(s)]
    cert={'schema':'CAP-7B-proof-1','binding':digest(i),'old':{'positive':[[p,sorted(pos[p]),list(A[p])] for p in P],'negative':N,'cover':tree,'nodes':serial(oldproof)},'cuts':cuts,'patch_negative':[[y,serial(s)] for y,s in sorted(negative.items())],'status':status,'mask':x,'cost':opt,'positive':positive,'master':master.proof([full^c['y'] for c in cuts],opt)}
    metrics={'attainable_unions':len(A),'old_maxima':len(P),'old_min_negative':len(N),'cuts':len(cuts),'oracle_calls':calls,'work_units':meter.n,'models_queried':len(cache),'old_negative_nodes':len(oldproof),'patch_negative_nodes':sum(map(len,negative.values())),'master_type':cert['master']['type'],'master_nodes':len(cert['master'].get('nodes',[])),'master_states_search':master.rec.cache_info().currsize,'anchor_implications':sum(sum(p&c['anchor']==c['anchor'] for p in P) for c in cuts),'obstruction_implications':sum(sum(p&c['b']==c['b'] for p in P) for c in cuts),'obstruction_literals_removed':sum(c['anchor'].bit_count()-c['b'].bit_count() for c in cuts)}
    return cert,metrics

if __name__=='__main__':
    import argparse,pathlib
    p=argparse.ArgumentParser();p.add_argument('instance');p.add_argument('output');p.add_argument('--max-work',type=int,default=20_000_000);a=p.parse_args()
    try:
        i=json.loads(pathlib.Path(a.instance).read_text(encoding='utf-8')); c,m=produce(i,a.max_work)
        pathlib.Path(a.output).write_text(json.dumps(c,sort_keys=True,indent=2)+'\n');print(json.dumps(m,sort_keys=True))
    except Limit as e: print('UNKNOWN:',e);raise SystemExit(3)
