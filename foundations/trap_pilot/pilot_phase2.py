"""Finite synthetic model checks; no empirical inference or external code execution."""
import itertools as it
import json, random
from pathlib import Path

SEED = 20261130

def subsets(v):
    v = tuple(sorted(v))
    return [frozenset(c) for k in range(len(v)+1) for c in it.combinations(v,k)]

def close(seed, rules):
    s=set(seed)
    while True:
        t=s|{v for x,v in rules if x<=s}
        if t==s: return frozenset(s)
        s=t

def trap(t,rules):
    return bool(t) and all(v not in t or bool(x&t) for x,v in rules)

def siphon(t, transitions):
    return bool(t) and all(not (out&t) or bool(inp&t) for inp,out in transitions)

def source_scc_threshold(v,rules,protected):
    # Only unary or empty antecedents; initial unconditional and protected closure removed.
    assert all(len(x)<=1 for x,_ in rules)
    r=v-close(protected,rules)
    if not r: return None
    edge=[(next(iter(x)),y) for x,y in rules if len(x)==1 and x<=r and y in r]
    reach={u:close({u},[(frozenset({a}),b) for a,b in edge]) for u in r}
    sccs={frozenset(w for w in reach[u] if u in reach[w]) for u in r}
    sources=[c for c in sccs if all(b not in c or a in c for a,b in edge)]
    return min(map(len,sources))

def exact_threshold(v,rules,protected):
    ts=[len(t) for t in subsets(v-protected) if trap(t,rules)]
    return min(ts) if ts else None

def check_repair():
    rng=random.Random(SEED)
    repair_cases=0; unary_cases=0
    for _ in range(400):
        n=rng.randint(1,7); v=frozenset(range(n)); ss=subsets(v)
        rules=[(rng.choice(ss),rng.randrange(n)) for _ in range(rng.randint(0,20))]
        transitions=[(x,x|{y}) for x,y in rules]
        for t in ss:
            # complement is a Horn-closed set iff no enabled rule adds a missing atom
            assert trap(t,rules)==(bool(t) and close(v-t,rules)==v-t)
            assert trap(t,rules)==siphon(t,transitions)
            repair_cases+=1
        # All faults including empty: remaining missing set is a maximal trap inside F.
        for f in ss:
            residual=v-close(v-f,rules)
            assert (bool(residual)==any(trap(t,rules) for t in ss if t<=f))
        unary=[(x,y) for x,y in rules if len(x)<=1]
        protected=frozenset(u for u in v if rng.randrange(4)==0)
        assert source_scc_threshold(v,unary,protected)==exact_threshold(v,unary,protected)
        unary_cases+=1
    return {'random_hypergraphs':400,'subset_cases':repair_cases,'unary_scc_instances':unary_cases}

def check_evidence():
    # For each item: outside U, U only, true but not L, or in L.
    v=range(4); triples=[]
    for tags in it.product(range(4),repeat=4):
        L={i for i in v if tags[i]==3}; R={i for i in v if tags[i]>=2}; U={i for i in v if tags[i]>=1}
        triples.append((L,R,U))
    count=0
    for L0,R0,U0 in triples:
        for L1,R1,U1 in triples:
            assert (L0-U1)<= (R0-R1) <= (U0-L1)
            if U0<=L1: assert R0<=R1
            count+=1
    return {'catalogue_size':4,'nested_triples_per_state':len(triples),'ordered_state_pairs':count}

def option_family(outcomes):
    # Each outcome is the set of challenges a single pre-reveal action can handle.
    catalogue=frozenset().union(*outcomes)
    return {j for j in subsets(catalogue) if any(j<=o for o in outcomes)}

def check_joint_options():
    a=[frozenset({'a','b'})]; b=[frozenset({'a'}),frozenset({'b'})]
    fa,fb=option_family(a),option_family(b)
    assert set().union(*a)==set().union(*b)
    assert fa>fb and fa-fb=={frozenset({'a','b'})}
    return {'marginal_options_A':2,'marginal_options_B':2,'joint_families_A_including_empty':len(fa),'joint_families_B_including_empty':len(fb),'lost_joint_option':['a','b']}

def check_coupled_worlds():
    # The possible world is held fixed across the rewrite.
    worlds=[({'a'},{'a'}),({'b'},{'b'})]
    L0=set.intersection(*(a for a,_ in worlds)); U0=set.union(*(a for a,_ in worlds))
    L1=set.intersection(*(b for _,b in worlds)); U1=set.union(*(b for _,b in worlds))
    rectangular_upper=U0-L1
    paired_upper=set.union(*(a-b for a,b in worlds))
    assert rectangular_upper=={'a','b'} and not paired_upper
    return {'separate_upper_possible_loss':sorted(rectangular_upper),'coupled_upper_possible_loss':sorted(paired_upper)}

def check_family_representation():
    # Every nonempty downward-closed family of subsets on a 3-element catalogue
    # is representable by one action per maximal member.
    v=frozenset(range(3)); powers=subsets(v); count=0
    for mask in range(1,1<<len(powers)):
        f={s for i,s in enumerate(powers) if mask>>i&1}
        if not all(set(subsets(s))<=f for s in f): continue
        maximal=[s for s in f if not any(s<t for t in f)]
        reconstructed=option_family(maximal)
        assert reconstructed==f
        forbidden=[s for s in powers if s not in f and all(t in f for t in subsets(s) if t!=s)]
        hitting=[s for s in powers if all(s&(v-m) for m in maximal)]
        assert set(forbidden)=={s for s in hitting if not any(t<s for t in hitting)}
        count+=1
    return {'catalogue_size':3,'downward_closed_nonempty_families':count}

def main():
    results={'scope':'synthetic finite assertions only; no empirical calibration','seed':SEED,'repair':check_repair(),'evidence':check_evidence(),'joint_options':check_joint_options(),'coupled_worlds':check_coupled_worlds(),'family_representation':check_family_representation(),'status':'PASS'}
    output=Path(__file__).with_name('pilot_phase2_results.json')
    output.write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))
if __name__=='__main__': main()
