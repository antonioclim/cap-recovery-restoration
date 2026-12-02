"""Independent finite checks of the boundary corollary and its limits.
Optional argument: extracted Phase 3B directory for the repeated-shock test.
"""
import itertools, json, sys
from pathlib import Path
from functools import reduce
from operator import or_

def req(cond,msg):
    if not cond: raise RuntimeError(msg)
def sub(x,y): return x&y==x
def join(es): return reduce(or_,es,0)
def maxima(F): return {x for x in F if not any(x!=y and sub(x,y) for y in F)}
def attainable(J):
    A={0}
    for e in J:A|={u|e for u in A}
    return A
def boundary(F,J):return maxima({join(e for e in J if sub(e,t)) for t in maxima(F)})
D=range(8)
F=[{x for x in D if s>>x&1} for s in range(1,256,2)]
F=[f for f in F if all(y in f for x in f for y in D if sub(y,x))]
checks=0
for s in range(128):
    J=[i for i in range(1,8) if s>>(i-1)&1]; A=attainable(J)
    for f in F:
        M=boundary(f,J);req(M==maxima(A&f),'boundary mismatch')
        for g in F:
            req((A&f<=g)==(M<=g),'preservation mismatch');checks+=1
req(boundary({0,1,2,3},[1])=={1},'unattainable maximum')
# Distinct labelled copies of envelope a; b occurs once. Old full; new singleton capacity.
counts=[]
for r in range(1,9):
    J=[1]*r+[2];lost=[s for s in range(1<<len(J)) if join(e for k,e in enumerate(J) if s>>k&1)==3]
    req(len(lost)==(1<<r)-1 and min(s.bit_count() for s in lost)==2,'duplication')
    counts.append({'copies_of_a':r,'labelled_lost':len(lost),'deduplicated_lost':1,'minimum_order':2})
result={'downsets_containing_empty':len(F),'catalogues':128,'preservation_checks':checks,'unattainable_maximum_counterexample':'old {a,b}; catalogue [{a}]; new only a; preservation holds','duplicates':counts}
if len(sys.argv)>1:
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    from insurance3b import Spec,compile
    from game import DecisionEngine
    sp=Spec(n=2,envelopes=(1,2,3),rounds=2,capacity=2,energy=4,audit=1,emergency=0,revocations=0,horizon=8,initial_rules=3,initial_certs=0,sensor='full')
    m,_=compile(sp);a=DecisionEngine(m).decide(3)['yes'];b=DecisionEngine(m).decide(4)['yes']
    req(a and not b,'repeated-shock counterexample')
    result['same_union_repeated_shocks']={'catalogue_masks':[1,2,3],'family_masks':[3,4],'union_masks':[3,3],'winning':[a,b],'rounds':2,'audit_budget':1,'energy':4,'horizon':8,'initial_certificates':0,'revocations':0}
print(json.dumps(result,indent=2,sort_keys=True))
