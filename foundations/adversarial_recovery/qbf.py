"""Explicit reduction from prenex quantified CNF to one-label bounded strong planning."""
from game import Game,require

def truth(quant,clauses):
    def rec(t,x):
        if t==len(quant):return all(any(x[abs(l)-1]==(l>0) for l in c) for c in clauses)
        ys=[rec(t+1,x+(b,)) for b in (False,True)]
        return all(ys) if quant[t]=='A' else any(ys)
    return rec(0,())
def reduction(quant,clauses):
    n=len(quant);require(bool(clauses) and all(q in ('A','E') for q in quant))
    # all states indexed by clause, stage, satisfied flag, public last bit (-1 or 0/1)
    states=[(j,t,s,b) for j in range(len(clauses)) for t in range(n+1) for s in (False,True) for b in (-1,0,1)]
    ids={s:i for i,s in enumerate(states)};trans=[];obs=[];goal=[]
    for i,(j,t,s,b) in enumerate(states):
        obs.append(str(t)+'|'+str(b));goal.append(t==n and s)
        if t==n:trans.append(((i,),(i,)));continue
        row=[]
        for a in (0,1):
            choices=(0,1) if quant[t]=='A' else (a,)
            row.append(tuple(sorted({ids[(j,t+1,s or ((t+1 if x else -(t+1)) in clauses[j]),x if quant[t]=='A' else -1)] for x in choices})))
        trans.append(tuple(row))
    init=tuple(ids[(j,0,False,-1)] for j in range(len(clauses)))
    return Game(('hidden-clause',),(init,),('0','1'),tuple(obs),tuple(goal),tuple(trans),n,'QBF-satisfaction')
