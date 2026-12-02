"""Finite EIC 3B: repeated adversarial shocks, mutable active rules, per-rule
certificate revocation and explicit vector resources. Declarative sandbox only.
Labels are fixed nonempty allowed-demand sets; at every shock the adversary
chooses any member of that set and optionally revokes the target certificate.
"""
from dataclasses import dataclass,asdict
from collections import deque
from game import Game,require

@dataclass(frozen=True)
class Spec:
    n:int=2
    envelopes:tuple=(1,2,3)
    rounds:int=2
    capacity:int=2
    energy:int=6
    audit:int=2
    emergency:int=0
    revocations:int=0
    horizon:int=10
    sensor:str='full'
    diagnose:bool=False
    diag_energy:int=1
    diag_audit:int=1
    initial_rules:int=3
    initial_certs:int=3
    def __post_init__(self):
        require(all(type(getattr(self,k)) is int for k in ('n','rounds','capacity','energy','audit','emergency','revocations','horizon','diag_energy','diag_audit','initial_rules','initial_certs')))
        require(self.n>0 and self.rounds>0 and 0<=self.capacity<=self.n)
        require(min(self.energy,self.audit,self.emergency,self.revocations,self.horizon,self.diag_energy,self.diag_audit)>=0)
        require(self.sensor in ('full','hidden','parity') and type(self.diagnose) is bool)
        require(len(set(self.envelopes))==len(self.envelopes) and all(type(x) is int and 0<x<1<<self.n for x in self.envelopes))
        require(0<=self.initial_rules<1<<self.n and self.initial_rules.bit_count()<=self.capacity)
        require(self.initial_certs>=0 and self.initial_certs&self.initial_rules==self.initial_certs)
# state: envelope, completed rounds, phase, current j, rules, certs,
# availability (0,1,3), energy, audit, emergency permits, revocation tokens, diagnosed
FAIL=None

def actions(sp):return ('idle','shock','diagnose','repair_p')+tuple(f'{a}:{i}' for a in ('add','drop','certify','repair_g') for i in range(sp.n))
def initial(sp,env):return (env,0,0,-1,sp.initial_rules,sp.initial_certs,3,sp.energy,sp.audit,sp.emergency,sp.revocations,0)
def goal(sp,s):return s is not None and s[1]==sp.rounds and s[6]==3 and s[2]==0
def obs(sp,s):
    if s is None:return 'FAIL'
    env,k,ph,j,r,q,av,b,v,e,z,d=s
    visible='?' if not ph else str(j) if d or sp.sensor=='full' else str(j%2) if sp.sensor=='parity' else '?'
    return '|'.join(map(str,(k,ph,r,q,av,b,v,e,z,d,visible)))
def step(sp,s,a):
    if s is None or goal(sp,s):return (s,)
    env,k,ph,j,r,q,av,b,v,e,z,d=s
    if a=='idle':return (s,)
    if a=='shock' and ph==0 and av==3:
        out=[]
        for i in range(sp.n):
            if env>>i&1:
                out.append((env,k,1,i,r,q,0,b,v,e,z,0))
                if z:out.append((env,k,1,i,r,q&~(1<<i),0,b,v,e,z-1,0))
        return tuple(sorted(set(out)))
    if a=='diagnose' and ph and sp.diagnose and not d and b>=sp.diag_energy and v>=sp.diag_audit:
        return ((env,k,ph,j,r,q,av,b-sp.diag_energy,v-sp.diag_audit,e,z,1),)
    if a=='repair_p' and ph and av==1 and b>=1:return ((env,k+1,0,-1,r,q,3,b-1,v,e,z,0),)
    if ':' in a:
        kind,ix=a.split(':');i=int(ix);bit=1<<i
        if kind in ('add','drop') and b and (av&1 or e):
            ne=e-int(not av&1)
            if kind=='add' and not r&bit and r.bit_count()<sp.capacity:return ((env,k,ph,j,r|bit,q,av,b-1,v,ne,z,d),)
            if kind=='drop' and r&bit:return ((env,k,ph,j,r&~bit,q&~bit,av,b-1,v,ne,z,d),)
        if kind=='certify' and r&bit and not q&bit and v:return ((env,k,ph,j,r,q|bit,av,b,v-1,e,z,d),)
        if kind=='repair_g' and ph and not av&1 and i==j and q&bit and b:return ((env,k,ph,j,r,q,av|1,b-1,v,e,z,d),)
    return (FAIL,)

def compile(sp):
    aa=actions(sp); states=[None];ids={None:0}; queue=deque();rows=[tuple((0,) for a in aa)]
    def intern(s):
        if s not in ids:ids[s]=len(states);states.append(s);queue.append(s)
        return ids[s]
    init=tuple((intern(initial(sp,e)),) for e in sp.envelopes)
    while queue:
        s=queue.popleft();require(ids[s]==len(rows))
        rows.append(tuple(tuple(sorted({intern(t) for t in step(sp,s,a)})) for a in aa))
    # Contract identifies terminal goal and scenario protocol, not resources/configuration.
    contract=f'EIC3B:restore-G-P-after-{sp.rounds}-shocks:n={sp.n}'
    return Game(tuple(f'env:{e}' for e in sp.envelopes),init,aa,tuple(obs(sp,s) for s in states),tuple(goal(sp,s) for s in states),tuple(rows),sp.horizon,contract),states

def audit_model(sp,M,states):
    """Independent guard enumeration (does not call step/obs/goal/initial)."""
    require(M.contract==f'EIC3B:restore-G-P-after-{sp.rounds}-shocks:n={sp.n}')
    require(M.labels==tuple(f'env:{e}' for e in sp.envelopes) and M.horizon==sp.horizon and len(states)==len(M.obs)==len(set(states)))
    expected_actions={'idle','shock','diagnose','repair_p'}|{f'{a}:{i}' for a in ('add','drop','certify','repair_g') for i in range(sp.n)}
    require(set(M.actions)==expected_actions)
    for mask,ii in zip(sp.envelopes,M.initial):require(len(ii)==1 and states[ii[0]]==(mask,0,0,-1,sp.initial_rules,sp.initial_certs,3,sp.energy,sp.audit,sp.emergency,sp.revocations,0))
    edges=0
    for sid,s in enumerate(states):
        legal={};terminal=s is not None and s[1]==sp.rounds and s[2]==0 and s[6]==3
        require(M.goal[sid]==terminal)
        if s is None:require(M.obs[sid]=='FAIL')
        else:
            env,k,ph,j,r,q,av,b,v,e,z,d=s
            require(env in sp.envelopes and 0<=k<=sp.rounds and ph in (0,1) and av in (0,1,3) and d in (0,1))
            require(0<=r<1<<sp.n and r.bit_count()<=sp.capacity and 0<=q and q&r==q)
            require(0<=b<=sp.energy and 0<=v<=sp.audit and 0<=e<=sp.emergency and 0<=z<=sp.revocations)
            require((ph==0 and j==-1 and av==3 and d==0) or (ph==1 and 0<=j<sp.n and env>>j&1 and av!=3 and k<sp.rounds))
            vis='?'
            if ph and (d or sp.sensor=='full'):vis=str(j)
            elif ph and sp.sensor=='parity':vis=str(j%2)
            require(M.obs[sid]=='|'.join(map(str,(k,ph,r,q,av,b,v,e,z,d,vis))))
            def setv(**kw):
                names=('env','k','ph','j','r','q','av','b','v','e','z','d'); vals=dict(zip(names,s));vals.update(kw);return tuple(vals[n] for n in names)
            legal['idle']={s}
            if ph==0:
                legal['shock']={setv(ph=1,j=i,av=0,d=0) for i in range(sp.n) if env&(1<<i)}
                if z:legal['shock']|={setv(ph=1,j=i,av=0,d=0,z=z-1,q=q-(q&(1<<i))) for i in range(sp.n) if env&(1<<i)}
            if ph and sp.diagnose and d==0 and b>=sp.diag_energy and v>=sp.diag_audit:legal['diagnose']={setv(b=b-sp.diag_energy,v=v-sp.diag_audit,d=1)}
            if ph and av==1 and b:legal['repair_p']={setv(k=k+1,ph=0,j=-1,av=3,b=b-1,d=0)}
            for i in range(sp.n):
                bit=1<<i;present=bool(r&bit);cert=bool(q&bit)
                if b and (av==1 or av==3 or e>0):
                    cost=e-(av==0)
                    if not present and r.bit_count()<sp.capacity:legal[f'add:{i}']={setv(r=r+bit,b=b-1,e=cost)}
                    if present:legal[f'drop:{i}']={setv(r=r-bit,q=q-(q&bit),b=b-1,e=cost)}
                if present and not cert and v:legal[f'certify:{i}']={setv(q=q+bit,v=v-1)}
                if ph and av==0 and i==j and cert and b:legal[f'repair_g:{i}']={setv(av=1,b=b-1)}
        for a,row in zip(M.actions,M.trans[sid]):
            exp={s} if terminal or s is None else legal.get(a,{None})
            require({states[t] for t in row}==exp,f'wrong transition {sid} {a}')
            edges+=len(row)
    return edges

def union_env(sp,C):
    out=0
    for i,env in enumerate(sp.envelopes):
        if C>>i&1:out|=env
    return out

def sequential_law(sp,C):
    """Exact oracle only for full reveal and no emergency edits. Revocation of
    target cert optional per shock, bounded in total. Kernel can certify anytime.
    """
    require(sp.sensor=='full' and sp.emergency==0)
    if C==0:return True
    U=union_env(sp,C)
    prep=(U&~sp.initial_rules).bit_count()+max(0,(U|sp.initial_rules).bit_count()-sp.capacity)
    certs=min(sp.rounds,max((env&~sp.initial_certs).bit_count() for i,env in enumerate(sp.envelopes) if C>>i&1)+sp.revocations)
    return U.bit_count()<=sp.capacity and prep+2*sp.rounds<=sp.energy and certs<=sp.audit and prep+3*sp.rounds+certs<=sp.horizon

def emergency_law(sp,C):
    """Exact one-round full-reveal oracle, with postfault edit permits.
    Enumerate pre-shock active masks; no pre-certification can improve worst
    case cost in this model, since kernel certifies the selected rule after fault.
    """
    require(sp.sensor=='full' and sp.rounds==1)
    if not C:return True
    U=union_env(sp,C)
    if sp.capacity==0:return False
    for R in range(1<<sp.n):
        if R.bit_count()>sp.capacity:continue
        pre=(R^sp.initial_rules).bit_count();ok=True
        for j in range(sp.n):
            bit=1<<j
            if not U&bit:continue
            edits=0 if R&bit else 1+int(R.bit_count()==sp.capacity)
            cert=int(not (R&sp.initial_certs&bit) or sp.revocations>0)
            if not (edits<=sp.emergency and pre+2+edits<=sp.energy and cert<=sp.audit and pre+3+edits+cert<=sp.horizon):ok=False;break
        if ok:return True
    return False
