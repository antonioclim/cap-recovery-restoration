"""Finite exact auxiliaries, not machine-checked general proofs."""
from game import Game,DecisionEngine,antichain,member,maximal,require
from checker3b import check_preservation

def boundary(ac,U):
    return [C for C in range(1,U+1) if not member(C,ac) and all(member(C^(1<<j),ac) for j in range(C.bit_length()) if C>>j&1)]
def bundle(before,after,old_engine=None,new_engine=None):
    require(before.labels==after.labels and before.horizon==after.horizon and before.contract==after.contract)
    old_engine=old_engine or DecisionEngine(before);new_engine=new_engine or DecisionEngine(after)
    require(old_engine.M==before and new_engine.M==after)
    a0=antichain(before);a1=antichain(after)
    p={'before_sha256':before.digest(),'after_sha256':after.digest(),'contract':before.contract}
    for C in a0:
        if not member(C,a1):
            for i in range(C.bit_length()):
                if C>>i&1 and not member(C^(1<<i),a1):C^=1<<i
            return dict(p,preserves=False,loss=C,old=old_engine.decide(C),new=new_engine.decide(C),subsets=[new_engine.decide(C^(1<<i)) for i in range(C.bit_length()) if C>>i&1])
    return dict(p,preserves=True,upper=list(a0),exclusions=[old_engine.decide(C) for C in boundary(a0,before.universe)],witnesses=[new_engine.decide(C) for C in a0])

def project(ac,E,nworld,ndemand):
    """Correlated initial evidence relation E; only demands present in E count.
    Labels ordered (world, demand). Strong guarantees on every allowed cell.
    """
    require(type(E) is int and 0<E<1<<(nworld*ndemand))
    groups=[sum(1<<(w*ndemand+j) for w in range(nworld) if E>>(w*ndemand+j)&1) for j in range(ndemand)]
    return maximal(sum(1<<j for j,group in enumerate(groups) if group and group & S==group) for S in ac)

def lift_demands(C,E,nworld,ndemand):
    return sum(1<<(w*ndemand+j) for w in range(nworld) for j in range(ndemand) if C>>j&1 and E>>(w*ndemand+j)&1)

def check_simulation(old,new,relation,action_map,obs_map):
    """Sufficient synchronous alternating refinement witness. Relation (old,new).
    Full state relation supplied, action/observation maps are fixed and public.
    No claim for unsynchronised macros or real implementations.
    """
    require(old.labels==new.labels and old.contract==new.contract and old.horizon==new.horizon)
    R=set(tuple(x) for x in relation)
    require(all(type(s) is int and type(t) is int and 0<=s<len(old.obs) and 0<=t<len(new.obs) for s,t in R))
    require(set(action_map)==set(old.actions) and all(v in new.actions for v in action_map.values()))
    require(set(obs_map)==set(new.obs) and all(v in old.obs for v in obs_map.values()))
    for i,ns in enumerate(new.initial):
        require(all(any((s,t) in R for s in old.initial[i]) for t in ns),'initial relation uncovered')
    for s,t in R:
        require(old.obs[s]==obs_map[new.obs[t]] and (not old.goal[s] or new.goal[t]),'observation/goal not preserved')
        for a,name in enumerate(old.actions):
            b=new.actions.index(action_map[name])
            require(all(any((sp,tp) in R for sp in old.trans[s][a]) for tp in new.trans[t][b]),'unmatched adversarial successor')
    return True

def adapt3a(table,contract='3A-lift'):
    return Game(table.labels,tuple((s,) for s in table.initial),table.actions,table.obs,table.goal,tuple(tuple((t,) for t in row) for row in table.trans),table.horizon,contract)
