"""Synthetic Evolutionary Insurance Challenge, declarative component/rule model.
Trusted interpreter, not native executable self-modifying software.
Component D_j is a surviving hidden support, G generator, P operational service.
After reveal G and P fail; active r_j: D_j -> G. Fixed G -> P.
The generator may edit the active catalogue only while G is available.
"""
from dataclasses import dataclass,asdict
from collections import deque
from epca import Table


@dataclass(frozen=True)
class Spec:
    n:int=4
    capacity:int=4
    budget:int=6
    horizon:int=7
    sensor:str='full'  # full, hidden, parity
    diagnose:bool=False
    diagnosis_cost:int=1
    initial_rules:int=0
    def __post_init__(self):
        assert self.n>=1 and 0<=self.capacity<=self.n and self.budget>=0 and self.horizon>=0
        assert self.sensor in ('full','hidden','parity') and self.diagnosis_cost>=0
        assert 0<=self.initial_rules<1<<self.n and self.initial_rules.bit_count()<=self.capacity

FAIL=(-1,-1,0,0,0,0)
# state: hidden j, phase (0 normal/1 fault), active rule mask, G/P bits, remaining budget, diagnosed

def actions(spec):
    return tuple(['idle','reveal','diagnose','repair_p']+[f'{kind}:{j}' for kind in ('add','drop','repair_g') for j in range(spec.n)])


def goal(s): return s!=FAIL and s[1]==1 and s[3]==3


def observe(spec,s):
    if s==FAIL: return 'FAIL'
    j,ph,rs,av,b,diag=s
    visible='?'
    if ph==1:
        if diag or spec.sensor=='full': visible=str(j)
        elif spec.sensor=='parity': visible=str(j%2)
    return f'{ph}|{rs}|{av}|{b}|{diag}|{visible}'


def transition(spec,s,a):
    if s==FAIL or goal(s): return s
    j,ph,rs,av,b,diag=s
    if a=='idle': return s
    if a=='reveal': return (j,1,rs,0,b,0) if ph==0 else FAIL
    if a=='diagnose':
        if ph==1 and spec.diagnose and not diag and b>=spec.diagnosis_cost:
            return (j,ph,rs,av,b-spec.diagnosis_cost,1)
        return FAIL
    if a=='repair_p':
        if ph==1 and av==1 and b>=1: return (j,ph,rs,3,b-1,diag)
        return FAIL
    kind,idx=a.split(':'); k=int(idx); bit=1<<k
    if kind=='add':
        if av&1 and not rs&bit and rs.bit_count()<spec.capacity and b>=1:
            return (j,ph,rs|bit,av,b-1,diag)
    elif kind=='drop':
        if av&1 and rs&bit and b>=1: return (j,ph,rs^bit,av,b-1,diag)
    elif kind=='repair_g':
        if ph==1 and not av&1 and k==j and rs&bit and b>=1:
            return (j,ph,rs,av|1,b-1,diag)
    return FAIL


def compile_model(spec):
    """Full reachable table; finite because edits/repairs consume nonnegative
    bounded resources and state variables are finite. No horizon truncation.
    """
    aa=actions(spec); init=[(j,0,spec.initial_rules,3,spec.budget,0) for j in range(spec.n)]
    states=[FAIL]; ids={FAIL:0}; q=deque()
    def add(s):
        if s not in ids:
            ids[s]=len(states); states.append(s); q.append(s)
        return ids[s]
    for s in init: add(s)
    rows=[tuple(0 for _ in aa)]
    while q:
        s=q.popleft(); assert ids[s]==len(rows)
        rows.append(tuple(add(transition(spec,s,a)) for a in aa))
    table=Table(tuple(f'demand_{j}' for j in range(spec.n)),tuple(ids[s] for s in init),aa,
                tuple(observe(spec,s) for s in states),tuple(goal(s) for s in states),tuple(rows),spec.horizon)
    return table, states


def audit_transition(spec,s,a,t):
    """Second implementation of declarative transition constraints, not calling
    transition(). Checks exact outputs including all rejection conditions.
    """
    if s==FAIL or (s[1]==1 and s[3]==3): return t==s
    j,ph,r,v,b,d=s
    # Define permissible successors via rule facts, not candidate code.
    legal={'idle':s}
    if ph==0: legal['reveal']=(j,1,r,0,b,0)
    if ph==1 and spec.diagnose and d==0 and b>=spec.diagnosis_cost:
        legal['diagnose']=(j,1,r,v,b-spec.diagnosis_cost,1)
    if b>=1:
        if ph==1 and v==1: legal['repair_p']=(j,1,r,3,b-1,d)
        for k in range(spec.n):
            present=bool(r&(1<<k)); generator=bool(v&1)
            if generator and not present and r.bit_count()<spec.capacity:
                legal[f'add:{k}']=(j,ph,r+(1<<k),v,b-1,d)
            if generator and present: legal[f'drop:{k}']=(j,ph,r-(1<<k),v,b-1,d)
            if ph==1 and not generator and present and j==k:
                legal[f'repair_g:{k}']=(j,1,r,v+1,b-1,d)
    return t==legal.get(a,FAIL)


def audit_model(spec,table,states):
    """Check initial bindings, goals, observations, and every transition."""
    assert table.labels==tuple(f'demand_{j}' for j in range(spec.n))
    assert table.horizon==spec.horizon and len(set(states))==len(states)==len(table.obs)
    assert set(table.actions)==set(['idle','reveal','diagnose','repair_p']+[f'{kind}:{j}' for kind in ('add','drop','repair_g') for j in range(spec.n)])
    for j,s in enumerate(table.initial): assert states[s]==(j,0,spec.initial_rules,3,spec.budget,0)
    n=0
    for i,s in enumerate(states):
        assert table.goal[i]==(s!=FAIL and s[1]==1 and s[3]==3)
        if s==FAIL: assert table.obs[i]=='FAIL'
        else:
            j,p,r,v,b,d=s
            assert 0<=j<spec.n and p in (0,1) and 0<=r<1<<spec.n and r.bit_count()<=spec.capacity
            assert v in (0,1,3) and 0<=b<=spec.budget and d in (0,1)
            a='?' if p==0 or (d==0 and spec.sensor=='hidden') else str(j if d or spec.sensor=='full' else j%2)
            assert table.obs[i]=='|'.join(map(str,(p,r,v,b,d,a)))
        for a,t in zip(table.actions,table.trans[i]):
            assert audit_transition(spec,s,a,states[t]); n+=1
    return n


def closed_form_member(spec,mask):
    """Independent exact analytical oracle for this specific challenge class.
    Not a heuristic or a claim about arbitrary finite models.
    """
    assert 0<=mask<1<<spec.n
    if mask==0:return True
    k=mask.bit_count()
    if k>spec.capacity:return False
    prep=(mask & ~spec.initial_rules).bit_count()+max(0,(spec.initial_rules|mask).bit_count()-spec.capacity)
    ids=[j for j in range(spec.n) if mask>>j&1]
    seen=ids if spec.sensor=='full' else ([j%2 for j in ids] if spec.sensor=='parity' else [0]*k)
    collision=len(set(seen))<k
    if collision and not spec.diagnose:return False
    cost=prep+2+(spec.diagnosis_cost if collision else 0)
    time=prep+3+int(collision)
    return cost<=spec.budget and time<=spec.horizon
