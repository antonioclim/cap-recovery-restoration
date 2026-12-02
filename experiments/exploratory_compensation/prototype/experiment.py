"""CAP 7A exploratory pilot. Deterministic finite models, no real-system activation.
Python standard library; historical inputs read only. Not a benchmark of runtime.
"""
from itertools import combinations, product
from pathlib import Path
import hashlib, json, random


def require(ok, msg):
    if not ok: raise ValueError(msg)


def subsets(n):
    return range(1 << n)


def bits(x):
    return [i for i in range(x.bit_length()) if x >> i & 1]


def sha(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def model(d, obs, rules, cap, budgets):
    return dict(d=d, obs=obs, rules=rules, cap=cap, budgets=budgets)


def solve(m, u):
    """Producer: explicit prepared subsets and block coverage."""
    blocks = {}
    for i in bits(u): blocks[m['obs'][i]] = blocks.get(m['obs'][i], 0) | 1 << i
    for k in range(min(m['cap'], len(m['rules'])) + 1):
        for s in combinations(range(len(m['rules'])), k):
            if any(sum(m['rules'][i][j+1] for i in s) > b for j,b in enumerate(m['budgets'])): continue
            if all(any(m['rules'][i][0] & q == q for i in s) for q in blocks.values()): return list(s)
    return None


def oracle(m, u):
    """Independent semantics: enumerate responses by observed label, derive necessary preparation."""
    fault_ids = bits(u)
    labels = sorted({m['obs'][i] for i in fault_ids})
    if not labels: return True
    options = []
    for label in labels:
        opts = [j for j, r in enumerate(m['rules']) if all(r[0] >> i & 1 for i in fault_ids if m['obs'][i] == label)]
        if not opts: return False
        options.append(opts)
    for response in product(*options):
        selected = set(response)
        if len(selected) <= m['cap'] and all(sum(m['rules'][j][axis+1] for j in selected) <= lim for axis,lim in enumerate(m['budgets'])): return True
    return False


def patch(base, edits, mask):
    # Joint addition of rules/slots and refinement of observations; installation
    # cost is separate from unchanged prospective preparation budgets.
    rules = [list(r) for r in base['rules']]; cap = base['cap']; obs = [[v] for v in base['obs']]
    for i in bits(mask):
        e = edits[i]
        if e['type']=='rule': rules.append(e['value'])
        elif e['type']=='slot': cap += e['value']
        elif e['type']=='probe':
            for f, v in enumerate(e['value']): obs[f].append(v)
        else: raise ValueError('unsupported edit')
    labels = {tuple(v):i for i,v in enumerate(sorted(set(tuple(v) for v in obs)))}
    return model(base['d'], [labels[tuple(v)] for v in obs], rules, cap, base['budgets'][:])


def cost(edits, s): return sum(edits[i]['cost'] for i in bits(s))


def boundary(m):
    f = [u for u in subsets(m['d']) if oracle(m,u)]
    return [u for u in f if not any(u!=v and u&v==u for v in f)]


def instance(name, old, base, edits):
    return dict(name=name, old=old, base=base, edits=edits)


def edit(t,v,c): return dict(type=t,value=v,cost=c)


def synthesize(inst):
    old,base,edits=inst['old'],inst['base'],inst['edits']; P=boundary(old)
    full=(1<<len(edits))-1; cuts=[]; calls=0
    candidates=sorted(subsets(len(edits)), key=lambda s:(cost(edits,s),s))
    def failure(s,u):
        nonlocal calls
        calls+=1
        return solve(patch(base,edits,s),u) is None
    while True:
        s=next((x for x in candidates if all(x & (full ^ c['max_failure']) for c in cuts)),None)
        if s is None:
            return dict(binding=sha(inst), status='IMPOSSIBLE', mask=None, cost=None, cuts=cuts, boundary=P, calls=calls)
        failed=next((u for u in P if failure(s,u)),None)
        if failed is None:
            return dict(binding=sha(inst), status='OPTIMAL', mask=s, cost=cost(edits,s), cuts=cuts, boundary=P, calls=calls)
        top=s
        for i in range(len(edits)):
            if not top>>i&1 and failure(top|1<<i,failed): top|=1<<i
        cuts.append(dict(obligation=failed,max_failure=top))


def verify(inst, cert):
    # Read-only independent response oracle, reconstruct full old family.
    require(cert['binding']==sha(inst),'binding')
    old,base,edits=inst['old'],inst['base'],inst['edits']
    all_old=[u for u in subsets(old['d']) if oracle(old,u)]
    full=(1<<len(edits))-1
    P=cert['boundary']; require(set(P)==set(boundary(old)) and len(P)==len(set(P)),'incomplete boundary')
    for cut in cert['cuts']:
        top=cut['max_failure']; u=cut['obligation']
        require(type(top) is int and 0<=top<=full and u in P,'bad cut')
        require(not oracle(patch(base,edits,top),u),'false cut')
        for i in range(len(edits)):
            if not top>>i&1: require(oracle(patch(base,edits,top|1<<i),u),'not maximal')
    allowed=[s for s in subsets(len(edits)) if all(s & (full ^ cut['max_failure']) for cut in cert['cuts'])]
    if cert['status']=='IMPOSSIBLE':
        require(not allowed and cert['mask'] is None and cert['cost'] is None,'unproved impossibility')
    else:
        s=cert['mask'];require(cert['status']=='OPTIMAL' and type(s) is int and s in allowed,'bad solution')
        require(all(oracle(patch(base,edits,s),u) for u in all_old),'loss')
        require(cert['cost']==cost(edits,s)==min(cost(edits,x) for x in allowed),'not optimal')
    return True


def exhaustive(inst):
    old,base,edits=inst['old'],inst['base'],inst['edits']
    obligations=[u for u in subsets(old['d']) if oracle(old,u)]
    P=boundary(old); calls=0; best=None; best_local=None
    for s in sorted(subsets(len(edits)),key=lambda s:(cost(edits,s),s)):
        m=patch(base,edits,s)
        if best_local is None and all(oracle(m,u) for u in obligations if u.bit_count()<=1): best_local=cost(edits,s)
        ok=True
        for u in P:
            calls+=1
            if not oracle(m,u):ok=False;break
        if ok: best=cost(edits,s);break
    return best,best_local,calls


def trade(k):
    even=[];odd=[]
    for a in range(1<<k):
        support=sum(1<<(2*i+((a>>i)&1)) for i in range(k))
        (odd if a.bit_count()%2 else even).append(support)
    hist=[];lost=gained=0;low_checks=0
    for u in subsets(2*k):
        a=sum(r&u==u for r in even); b=sum(r&u==u for r in odd)
        if u.bit_count()<k:
            require(a==b,'trade lower order')
            low_checks+=1
        if a and not b: require(u.bit_count()==k,'wrong loss order');lost+=1
        if b and not a: require(u.bit_count()==k,'wrong gain order');gained+=1
    require(lost==gained==1<<(k-1),'wrong trade counts')
    return dict(order=k,faults=2*k,rules_each=len(even),lower_order_subset_checks=low_checks,lost=lost,gained=gained,common_capacity=1)


def incompatible(S, u):
    forbidden=[]
    for b in sorted((v for v in subsets(u.bit_length()) if v and v&u==v), key=lambda x:(x.bit_count(),x)):
        if not any(r&b==b for r in S) and not any(b&a==a for a in forbidden):forbidden.append(b)
    return forbidden


def sensor_check():
    # Every pair can share a response; a triple cannot. A binary probe suffices;
    # full fault identification is unnecessary. Verify equivalence for all
    # probe subsets in randomly generated support families.
    rng=random.Random(74102); trials=0
    for _ in range(100):
        d=4;u=15; S=[rng.randrange(1,16) for _ in range(3)]
        probes=[[rng.randrange(2) for _ in range(d)] for _ in range(3)]
        obstructions=incompatible(S,u)
        for mask in subsets(len(probes)):
            obs=[tuple(probes[i][j] for i in bits(mask)) for j in range(d)]
            labels={v:i for i,v in enumerate(sorted(set(obs)))}
            m=model(d,[labels[v] for v in obs],[[r,0,0] for r in S],len(S),[0,0])
            hitting=all(any(len({probes[i][j] for j in bits(b)})>1 for i in bits(mask)) for b in obstructions)
            require(hitting==oracle(m,u),'hyperedge equivalence');trials+=1
    S=[3,5,6]; obs=incompatible(S,7)
    require(obs==[7],'triple obstruction')
    require(oracle(model(3,[0,0,1],[[r,0,0] for r in S],3,[0,0]),7),'binary probe')
    return dict(random_probe_subset_checks=trials,triple_minimal_obstruction=bits(obs[0]),pairwise_conflicts=0,binary_probe_labels=[0,0,1],distinct_observations=2,full_diagnosis=False)


def cases():
    s=[[1<<i,1,1] for i in range(4)]
    old=model(4,[0,1,2,3],s,4,[4,4]); base=model(4,[0,0,2,3],s,3,[4,4])
    # G3 support table: shared checkpoint rule support 3 already physically checked historically.
    # New installation prices and probe interpretation are hypothetical; no native trial here.
    E=[edit('rule',[3,1,1],3),edit('slot',1,1),edit('probe',[0,1,0,0],1)]
    yield instance('G3-derived: complementary slot and probe',old,base,E)
    yield instance('G3-derived: compound cheaper',old,base,[edit('rule',[3,1,1],1),E[1],E[2]])
    yield instance('G3-derived: impossible without missing actions',old,base,[E[1]])
    # Many incomparable old maximal obligations. Local cheap pair repairs
    # need six distinct actions, whereas one capacity expansion costs three.
    old2=model(4,[0,1,2,3],s,2,[4,4]);base2=model(4,[0,1,2,3],s,1,[4,4]);
    yield instance('shared architecture versus local pair repair',old2,base2,[edit('slot',1,3)]+[edit('rule',[(1<<i)|(1<<j),1,1],1) for i,j in combinations(range(4),2)])
    yield instance('no regression',old,old,E)
    rng=random.Random(74103)
    for j in range(64):
        d=4;rules=[[rng.randrange(1,16),rng.randrange(1,3),rng.randrange(1,3)] for _ in range(4)]
        old=model(d,list(range(d)),rules,rng.randrange(1,4),[4,4]);base=model(d,[rng.randrange(2) for _ in range(d)],rules[:rng.randrange(1,5)],rng.randrange(0,3),[4,4])
        edits=[edit('slot',1,rng.randrange(1,4)),edit('probe',[rng.randrange(2) for _ in range(d)],rng.randrange(1,4))]+[edit('rule',[rng.randrange(1,16),1,1],rng.randrange(1,4)) for _ in range(3)]
        yield instance(f'exploratory-{j:02d}',old,base,edits)


def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);args=p.parse_args()
    results=[];certs=[];bad_rejected=0
    for inst in cases():
        cert=synthesize(inst);verify(inst,cert)
        best,local,calls=exhaustive(inst);require(best==cert['cost'],'exhaustive mismatch')
        # Cross-check monotonicity on all edit sets and all fault subsets, and
        # producer against independent semantics, for every exploratory case.
        monotone=0; tests=0;E=inst['edits'];base=inst['base']
        for s in subsets(len(E)):
            m=patch(base,E,s)
            for u in subsets(base['d']):
                f=oracle(m,u);require(f==(solve(m,u) is not None),'oracle mismatch');tests+=1
                if f:
                    for i in range(len(E)):
                        if not s>>i&1:require(oracle(patch(base,E,s|1<<i),u),'nonmonotone patch');monotone+=1
        for field,val in [('binding','wrong'),('boundary',[]),('cost',-1)]:
            bad=dict(cert);bad[field]=val
            try:verify(inst,bad)
            except ValueError:bad_rejected+=1
            else:raise ValueError('tamper accepted')
        results.append(dict(name=inst['name'],status=cert['status'],cost=cert['cost'],selected=bits(cert['mask']) if cert['mask'] is not None else [],singleton_only_cost=local,boundary_size=len(cert['boundary']),cuts=len(cert['cuts']),producer_query_calls=cert['calls'],exhaustive_boundary_calls=calls,semantic_crosschecks=tests,monotonicity_edges=monotone))
        certs.append({'instance':inst,'certificate':cert})
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    summary={'scope':'exploratory finite models; no timing, no native activation; synthetic installation costs','trade':[trade(k) for k in range(2,8)],'sensor':sensor_check(),'instances':results,'tamper_rejections':bad_rejected}
    for name,obj in [('summary.json',summary),('certificates.json',certs)]: (out/name).write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'cases':len(results),'optimal':sum(r['status']=='OPTIMAL' for r in results),'impossible':sum(r['status']=='IMPOSSIBLE' for r in results),'crosschecks':sum(r['semantic_crosschecks'] for r in results),'monotonicity_edges':sum(r['monotonicity_edges'] for r in results),'tamper_rejections':bad_rejected,'sensor':summary['sensor'],'named':results[:5],'trade':summary['trade']},indent=2))

if __name__=='__main__':main()
