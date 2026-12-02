"""Monotone, persistent repairs between rule-set mutations. Vector costs (cost,time).
One rule adds one absent component. No side effects, deletion, or faults mid-plan.
"""
from itertools import product
from functools import lru_cache


def pareto(vectors):
    out=[]
    for x in sorted(set(vectors)):
        if not any(all(a<=b for a,b in zip(y,x)) for y in out): out.append(x)
    return tuple(out)


def dominates(x,y): return all(a<=b for a,b in zip(x,y))


def profile(n,rules,initial):
    """DP on availability sets, vector cost front at every exact state.
    Rule tuple: (antecedent_mask, output_index, resource_cost, duration).
    """
    U=1<<n; dp=[() for _ in range(U)];dp[initial]=((0,0),)
    # Every transition adds one bit, thus numeric mask strictly increases.
    for s in range(initial,U):
        if not dp[s]:continue
        for x,v,c,t in rules:
            if s&x==x and not s>>v&1:
                ns=s|(1<<v)
                dp[ns]=pareto((*dp[ns],*((a+c,b+t) for a,b in dp[s])))
    return tuple(dp)


def target_front(dp,target):
    return pareto(x for s,front in enumerate(dp) if s&target==target for x in front)


def local_replacement(n,old,new,protected=0):
    """Necessary and sufficient for all contexts, targets, vector budgets.
    Returns a failing old rule, or None if every local obligation holds.
    """
    cached={}
    for x,v,c,t in old:
        initial=x|protected
        if initial not in cached:cached[initial]=profile(n,new,initial)
        if not any(dominates(y,(c,t)) for y in target_front(cached[initial],1<<v)):
            return (x,v,c,t)
    return None


def global_replacement(n,old,new,protected=0):
    for initial in range(1<<n):
        if initial&protected!=protected:continue
        d0,d1=profile(n,old,initial),profile(n,new,initial)
        for target in range(1<<n):
            b=target_front(d1,target)
            if any(not any(dominates(y,x) for y in b) for x in target_front(d0,target)):
                return False
    return True


def brute_front(n,rules,initial,target):
    """Enumerate sequences with no redundant actions; independent dominance test."""
    out=set()
    def visit(s,c,t):
        if s&target==target:out.add((c,t));return
        for prem,v,dc,dt in rules:
            if s&prem==prem and s&(1<<v)==0:visit(s|(1<<v),c+dc,t+dt)
    visit(initial,0,0)
    return tuple(sorted(x for x in out if not any(y!=x and y[0]<=x[0] and y[1]<=x[1] for y in out)))


def unary_arborescence_cost(n,rules,initial):
    """Enumerative oracle for small directed spanning forests, not Edmonds' algorithm.
    All rules unary or empty; one incoming arc per noninitial vertex.
    Add a superroot (-1), treat empty rule and initial predecessor as root.
    """
    todo=[v for v in range(n) if not initial>>v&1]; options=[]
    for v in todo:
        edges=[]
        for x,w,c,t in rules:
            assert x.bit_count()<=1
            if w!=v:continue
            p=x.bit_length()-1
            if x&initial:p=-1
            edges.append((p,c))
        options.append(edges)
    best=None
    for choices in product(*options):
        parents=dict(zip(todo,(p for p,c in choices)))
        valid=True
        for v in todo:
            seen=set();cur=v
            while cur!=-1:
                if cur in seen or cur not in parents:valid=False;break
                seen.add(cur);cur=parents[cur]
            if not valid:break
        if valid:
            cost=sum(c for p,c in choices);best=cost if best is None else min(best,cost)
    return best


def bounded_plan(n,rules,initial,target,budget):
    """Find one cost/time-bounded replacement plan. None is search failure
    (exact in this finite monotone model). No arbitrary source execution."""
    @lru_cache(None)
    def visit(s,c,t):
        if s&target==target:return ()
        for i,(prem,v,dc,dt) in enumerate(rules):
            if s&prem==prem and not s>>v&1 and dc<=c and dt<=t:
                p=visit(s|(1<<v),c-dc,t-dt)
                if p is not None:return (i,)+p
        return None
    return visit(initial,*budget)


def replacement_certificate(n,old,new,protected=0):
    """A positive local-to-global certificate; one bounded plan per old rule."""
    plans=[]
    for x,v,c,t in old:
        p=bounded_plan(n,new,x|protected,1<<v,(c,t))
        if p is None:return None
        plans.append(p)
    return {'protected':protected,'plans':plans}
