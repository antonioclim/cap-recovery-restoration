"""Deterministic 7B correctness/adversarial tests. NOT a performance campaign.
Run from the package root: python kernel/run_audit.py --out results/recheck
"""
import argparse, copy, csv, hashlib, itertools, json, random, subprocess, sys, tempfile
from pathlib import Path
import producer, checker

ROOT=Path(__file__).resolve().parents[1]

def require(c,s):
    if not c:raise RuntimeError(s)

def model(d,obs,rules,cap,budget):return dict(d=d,obs=obs,rules=rules,cap=cap,budgets=budget)
def edit(t,v,c):return dict(type=t,value=v,cost=c)
def inst(name,old,base,edits,cat=None):
    return dict(schema='CAP-7B-instance-1',name=name,old=old,base=base,edits=edits,catalogue=[1<<i for i in range(old['d'])] if cat is None else cat)
def selected(mask,n):return [j for j in range(n) if mask&(1<<j)]
def ref_patch(i,x):
    b=copy.deepcopy(i['base']);E=[i['edits'][j] for j in selected(x,len(i['edits']))]
    b['cap']+=sum(e['value'] for e in E if e['type']=='slot')
    b['budgets']=[z+sum(e['value'][j] for e in E if e['type']=='budget') for j,z in enumerate(b['budgets'])]
    b['rules']+= [e['value'] for e in E if e['type']=='rule']
    b['obs']=[tuple([v]+[e['value'][f] for e in E if e['type']=='probe']) for f,v in enumerate(b['obs'])]
    return b

def ref_feasible(m,u):
    """Third implementation: complete preparations, then explicit policy existence."""
    fs=selected(u,m['d']);cells=[set(f for f in fs if m['obs'][f]==v) for v in set(m['obs'][f] for f in fs)]
    rules=[set(selected(r[0],m['d'])) for r in m['rules']]
    for k in range(min(m['cap'],len(rules))+1):
        for s in itertools.combinations(range(len(rules)),k):
            if any(sum(m['rules'][r][j+1] for r in s)>b for j,b in enumerate(m['budgets'])):continue
            if all(any(cell<=rules[r] for r in s) for cell in cells):return True
    return False

def unions(c):
    u={0}
    for m in c:u.update([v|m for v in u])
    return sorted(u)

def ref_audit(i,c):
    A=unions(i['catalogue']);old=[u for u in A if ref_feasible(i['old'],u)]
    P=sorted(u for u in old if not any(u!=v and u&v==u for v in old))
    require(P==[p[0] for p in c['old']['positive']],i['name']+' old frontier')
    E=i['edits'];all_masks=range(1<<len(E));f={};decisions=0;monotone=0
    for x in all_masks:
        m=ref_patch(i,x);s=producer.Solver(producer.patched(i,x),producer.Meter(20_000_000))
        for u in A:
            v=ref_feasible(m,u);require(v==(s.solve(u) is not None),i['name']+' semantics');f[x,u]=v;decisions+=1
    for x in all_masks:
        for j in range(len(E)):
            if x&(1<<j):continue
            for u in A:
                if f[x,u]:require(f[x|(1<<j),u],i['name']+' monotonicity');monotone+=1
    possible=[x for x in all_masks if all(f[x,u] for u in old)]
    best=min((sum(E[j]['cost'] for j in selected(x,len(E))) for x in possible),default=None)
    require(best==c['cost'],i['name']+' global optimum')
    # Generator maximality/minimality are optional strengths, not checker assumptions.
    stronger=0
    for cut in c['cuts']:
        y=cut['y'];b=cut['b'];m=ref_patch(i,y)
        require(not ref_feasible(m,b),'rectangle root feasible')
        for j in selected(b,i['old']['d']):
            require(ref_feasible(m,b^(1<<j)),'obstruction not minimal');stronger+=1
        for j in range(len(E)):
            if not y&(1<<j):require(ref_feasible(ref_patch(i,y|(1<<j)),b),'patch not maximal');stronger+=1
    return dict(reference_decisions=decisions,positive_monotonicity_edges=monotone,extremality_checks=stronger,reference_feasible_edits=len(possible))

def parity_models(k):
    d=2*k;even=[];odd=[]
    for t in range(1<<k):
        u=sum(1<<(2*j+((t>>j)&1)) for j in range(k));(odd if t.bit_count()%2 else even).append(u)
    old=model(d,[0]*d,[[u,1] for u in even],1,[2]);base=model(d,[0]*d,[[u,1] for u in odd],1,[2])
    return old,base,even,odd,[1,1]+[0]*(d-2)

def designed_cases():
    m=model(3,[0,0,0],[[3],[5]],1,[]);b=model(3,[0,0,0],[[2],[4]],1,[])
    yield inst('shared obstruction',m,b,[edit('rule',[7],2)])
    yield inst('overlapping duplicate catalogue',m,b,[edit('rule',[7],2)],[3,5,0,3,2])
    yield inst('empty catalogue',m,b,[],[])
    yield inst('unattainable singleton sub-obstruction',m,b,[edit('rule',[7],2)],[3,5])
    yield inst('empty recovery',model(2,[0,1],[],0,[]),model(2,[0,0],[],0,[]),[])
    yield inst('singleton impossible with probes',model(2,[0,1],[[1],[2]],2,[]),model(2,[0,0],[[1]],1,[]),[edit('probe',[0,1],0),edit('slot',1,0)])
    yield inst('zero cost alternatives',m,b,[edit('rule',[7],0),edit('rule',[7],0)])
    # Set-cover triangle: all 3 cuts have size two. Integer packing bound 1, exact optimum 2.
    yield inst('triangle integer packing gap',model(3,[0]*3,[[1],[2],[4]],1,[]),model(3,[0]*3,[],1,[]),[edit('rule',[3],1),edit('rule',[5],1),edit('rule',[6],1)])
    m2=model(2,[0,1],[[1,1,1],[2,1,1]],2,[2,2]);b2=model(2,[0,0],[[1,1,1],[2,1,1]],1,[1,1])
    yield inst('joint probe slot and resource expansions',m2,b2,[edit('slot',1,1),edit('probe',[0,1],1),edit('budget',[1,0],1),edit('budget',[0,1],1)])
    yield inst('zero increment and zero support',m,b,[edit('slot',0,0),edit('rule',[0],0),edit('probe',[5,5,5],0),edit('rule',[7],1)])
    for k in (2,3):
        old,base,even,_,probe=parity_models(k)
        yield inst(f'parity mixed edits k={k}',old,base,[edit('slot',1,1),edit('probe',probe,1)]+[edit('rule',[u,1],1) for u in even])

def fresh_cases():
    r=random.Random(7412026)
    for j in range(128):
        d=r.randint(2,5);axes=r.randint(0,2)
        def m():return model(d,[r.randrange(d) for _ in range(d)],[[r.randrange(1<<d)]+[r.randrange(3) for _ in range(axes)] for _ in range(r.randrange(6))],r.randrange(5),[r.randrange(5) for _ in range(axes)])
        old=m();base=m();ed=[]
        for _ in range(r.randrange(5)):
            t=r.choice(['slot','probe','budget','rule']);v={'slot':r.randrange(3),'probe':[r.randrange(3) for _ in range(d)],'budget':[r.randrange(3) for _ in range(axes)],'rule':[r.randrange(1<<d)]+[r.randrange(3) for _ in range(axes)]}[t];ed.append(edit(t,v,r.randrange(4)))
        cat=None if j%3==0 else [r.randrange(1<<d) for _ in range(r.randrange(8))]
        yield inst(f'fresh-audit-{j:03}',old,base,ed,cat)

def parity_audit():
    rows=[]
    for k in range(2,8):
        old,base,even,odd,probe=parity_models(k)
        i=inst('trade',old,base,[edit('slot',1,1),edit('probe',probe,1)])
        ms=[ref_patch(i,x) for x in range(4)];checks=0
        for u in even:
            require(ref_feasible(old,u),'old parity')
            for x,m in enumerate(ms):require(ref_feasible(m,u)==(x==3),'joint complementarity');checks+=1
            require(sum(u&v==u for v in even)==1,'one repair rule per lost maximum')
        rows.append(dict(k=k,faults=2*k,rules_each=len(even),lost_maxima=len(even),rule_only_optimum=len(even),mixed_optimum=2,ratio=len(even)/2,independent_recovery_checks=checks,feasible_families_each=3**k-2**(k-1)))
    return rows

def sensor_audit():
    # Generalise the fixed-preparation 7A equivalence to original nontrivial partitions.
    rng=random.Random(749991);tests=0;singles=0;hyper=0
    for j in range(192):
        d=rng.randrange(2,6);U=rng.randrange(1<<d);labels=[rng.randrange(3) for _ in range(d)];S=[rng.randrange(1<<d) for _ in range(rng.randrange(5))];probes=[[rng.randrange(3) for _ in range(d)] for _ in range(3)]
        cells=[sum(1<<f for f in selected(U,d) if labels[f]==v) for v in set(labels)];H=[]
        for q in cells:
            local=[]
            for b in sorted((b for b in range(1,1<<d) if b&q==b),key=lambda b:(b.bit_count(),b)):
                if not any(b&a==b for a in S) and not any(b&h==h for h in local):local.append(b)
            H+=local
        singles+=sum(b.bit_count()==1 for b in H);hyper+=sum(b.bit_count()>=3 for b in H)
        for x in range(8):
            satisfied=all(any(len({probes[p][f] for f in selected(b,d)})>1 for p in selected(x,3)) for b in H)
            # With all selected rules prepared and zero costs, feasibility exactly equals common response in every cell.
            obs=[tuple([labels[f]]+[probes[p][f] for p in selected(x,3)]) for f in range(d)]
            m=model(d,obs,[[s] for s in S],len(S),[])
            require(satisfied==ref_feasible(m,U),'hyperedge equivalence');tests+=1
    targeted=[]
    for k in range(3,8):
        U=(1<<k)-1; supports=[U^(1<<j) for j in range(k)]
        m=model(k,[0]*k,[[s] for s in supports],k,[])
        require(not ref_feasible(m,U),'targeted hyperedge must fail')
        require(all(ref_feasible(m,U^(1<<j)) for j in range(k)),'targeted minimality')
        m['obs']=[0]*(k-1)+[1];require(ref_feasible(m,U),'targeted binary split')
        targeted.append(dict(order=k,proper_deletion_checks=k,initial_feasible=False,refined_feasible=True))
    return dict(fixtures=192,probe_subset_checks=tests,singleton_obstructions=singles,higher_order_obstructions=hyper,targeted_higher_order=targeted)

def regressions():
    # A failing maximal edit set cannot justify a cut when an additional edit can remove support.
    # One edit A restores, another B removes support. At {A,B} failure, but {A} succeeds.
    require(ref_feasible(model(1,[0],[[1]],1,[]),1) and not ref_feasible(model(1,[0],[],1,[]),1),'nonmonotone witness')
    # The entire frontier, not the family cardinality, is the admission obligation.
    old,base,even,odd,_=parity_models(3);require(len(even)==len(odd) and set(even).isdisjoint(odd),'balanced loss')
    # Pairwise ambiguity can be insufficient: three pair-supports, no common triple.
    m=model(3,[0,0,0],[[3],[5],[6]],3,[])
    require(all(ref_feasible(m,u) for u in (3,5,6)) and not ref_feasible(m,7),'triple obstruction')
    m['obs']=[0,0,1];require(ref_feasible(m,7),'recovery without full diagnosis')
    return ['nonmonotone edit counterexample','balanced loss/gain','triple ambiguity and binary remedy']

def mutations(i,c):
    def change(label,fn):
        q=copy.deepcopy(c);fn(q);return label,i,q
    yield change('wrong binding',lambda q:q.update(binding='0'*64))
    yield change('unknown field',lambda q:q.update(extra=1))
    yield change('unknown schema',lambda q:q.update(schema='unknown'))
    yield change('missing status',lambda q:q.pop('status'))
    yield change('status forgery',lambda q:q.update(status='OPTIMAL' if q['status']=='IMPOSSIBLE' else 'IMPOSSIBLE'))
    yield change('empty old boundary',lambda q:q['old'].update(positive=[]))
    yield change('duplicate old maximum',lambda q:q['old']['positive'].append(copy.deepcopy(q['old']['positive'][0])))
    yield change('Boolean old maximum',lambda q:q['old']['positive'][0].__setitem__(0,False))
    yield change('float old maximum',lambda q:q['old']['positive'][0].__setitem__(0,float(q['old']['positive'][0][0])))
    yield change('invalid attainment',lambda q:q['old']['positive'][0][2].append(len(i['catalogue'])))
    yield change('bad cover',lambda q:q['old'].update(cover=['p',2**i['old']['d']]))
    if c['old']['cover'][0]=='b':
        yield change('incomplete cover branch',lambda q:q['old']['cover'].pop())
    if c['old']['nodes']:
        yield change('missing old negative node',lambda q:q['old']['nodes'].pop(0))
        yield change('duplicate old negative node',lambda q:q['old']['nodes'].append(copy.deepcopy(q['old']['nodes'][0])))
        yield change('Boolean residual budget',lambda q:q['old']['nodes'][0][1].__setitem__(0,False))
    if c['cuts']:
        yield change('unanchored obstruction',lambda q:q['cuts'][0].update(b=0))
        yield change('out-of-domain edit mask',lambda q:q['cuts'][0].update(y=2**len(i['edits'])))
        yield change('missing patch proof',lambda q:q.update(patch_negative=[]))
        yield change('missing negative root/child',lambda q:q['patch_negative'][0][1].pop(0))
        yield change('wrong negative scope',lambda q:q['patch_negative'][0].__setitem__(0,2**len(i['edits'])))
        yield change('duplicate cut',lambda q:q['cuts'].append(copy.deepcopy(q['cuts'][0])))
    if c['status']=='OPTIMAL':
        yield change('Boolean objective',lambda q:q.update(cost=False))
        yield change('inflated objective',lambda q:q.update(cost=q['cost']+1))
        yield change('Boolean selected mask',lambda q:q.update(mask=False))
        yield change('missing positive witness',lambda q:q['positive'].pop())
        yield change('invalid rule index',lambda q:q['positive'][0][1].append(10000))
        if c['positive'][0][1]:
            yield change('duplicate prepared rule',lambda q:q['positive'][0][1].append(q['positive'][0][1][0]))
        if c['master']['type']=='packing':
            yield change('bad packing length',lambda q:q['master']['weights'].append(1))
            if c['master']['weights']:
                yield change('false packing bound',lambda q:q['master']['weights'].__setitem__(0,q['master']['weights'][0]+1))
        else:
            yield change('missing master state',lambda q:q['master']['nodes'].pop(0))
            yield change('false master value',lambda q:q['master']['nodes'][0].__setitem__(1,999999))
    else:
        yield change('forged impossibility proof',lambda q:q.update(master={'type':'packing','weights':[0]*len(q['cuts'])}))
    # Change input AND rebind to ensure schema validation cannot be bypassed by computing a fresh hash.
    for name,fn in [('negative capacity',lambda j:j['base'].update(cap=-1)),('Boolean capacity',lambda j:j['base'].update(cap=True)),('unknown edit type',lambda j:j['edits'].append({'type':'remove','cost':0,'value':0})),('float cost',lambda j:j['edits'].append({'type':'slot','cost':0.0,'value':0})),('bad context',lambda j:j['catalogue'].append(2**j['old']['d']))]:
        j=copy.deepcopy(i);fn(j);q=copy.deepcopy(c);q['binding']=checker.binding(j);yield name,j,q

def coherent_attacks(records):
    attacks=[]
    def reject(name,i,c):
        r=checker.outcome(i,c);require(r['status'] in ('REJECTED','UNKNOWN'),'coherent forgery accepted: '+name);attacks.append(dict(test=name,status=r['status'],reason=r['reason']))
    lookup={r['instance']['name']:r for r in records}
    r=lookup['shared obstruction'];i=r['instance'];c=r['certificate']
    q=copy.deepcopy(c);q['old']['positive'].pop();reject('omit one attainable positive maximum',i,q)
    q=copy.deepcopy(c);q['old']['cover']=['p',q['old']['positive'][0][0]];reject('claim one positive covers entire catalogue',i,q)
    # Fabricate a false proof at a feasible root with an actual feasible terminal child.
    q=copy.deepcopy(c);q['old']['negative']=[3];q['old']['positive']=[v for v in q['old']['positive'] if v[0]!=3];q['old']['nodes']=[[[3],[1]]];reject('false old negative at a feasible union',i,q)
    # Full patch actually preserves every old maximum. Forge a negative root,
    # then try to turn it into an empty cut / global impossibility.
    q=copy.deepcopy(c);p=q['old']['positive'][0][0];full=(1<<len(i['edits']))-1;q['cuts']=[{'anchor':p,'b':p,'y':full}];q['patch_negative']=[[full,[[[p],[1]]]]];q.update(status='IMPOSSIBLE',mask=None,cost=None,positive=[],master={'type':'empty_cut'});reject('fake full-patch impossibility',i,q)
    r=lookup['triangle integer packing gap'];i=r['instance'];c=r['certificate'];require(c['master']['type']=='dag','triangle missing DAG')
    q=copy.deepcopy(c);root=max(q['master']['nodes'],key=lambda x:len(x[0]));root[2]=0;reject('DAG pivot does not branch on residual clause',i,q)
    q=copy.deepcopy(c);q['master']={'type':'packing','weights':[1]*len(q['cuts'])};reject('invalid integral packing overdraw',i,q)
    q=copy.deepcopy(c);q['master']['nodes'].append([[7],0,7]);reject('unreachable master proof node',i,q)
    # Cost and binding are changed coherently but resource/proof semantics still govern.
    r=lookup['joint probe slot and resource expansions'];i=r['instance'];c=r['certificate'];q=copy.deepcopy(c);q['mask']&=~1;q['cost']=sum(e['cost'] for j,e in enumerate(i['edits']) if q['mask']&(1<<j));reject('cheaper patch lacking required slot',i,q)
    return attacks

def cli_audit(i,c):
    cases=[]
    def run(label,ip,cp,args,expected):
        proc=subprocess.run([sys.executable,*(['-O'] if sys.flags.optimize else []),str(ROOT/'kernel/checker.py'),str(ip),str(cp),*args],capture_output=True,text=True,timeout=10)
        result=json.loads(proc.stdout);require(result['status']==expected or expected=='NO_ACCEPT' and result['status'] in ('UNKNOWN','REJECTED'),f'CLI {label}: {result}')
        require(proc.returncode==(0 if result['status'].startswith('VERIFIED_') else 3 if result['status']=='UNKNOWN' else 2),'CLI exit status')
        cases.append(dict(test=label,status=result['status'],returncode=proc.returncode))
    with tempfile.TemporaryDirectory() as td:
        t=Path(td);ip=t/'i.json';cp=t/'c.json';ip.write_text(json.dumps(i));cp.write_text(json.dumps(c));run('valid proof',ip,cp,[],'VERIFIED_'+c['status']);run('work exhaustion',ip,cp,['--max-work','1'],'UNKNOWN');run('byte exhaustion',ip,cp,['--max-bytes','8'],'UNKNOWN');run('missing file',ip,t/'missing.json',[],'UNKNOWN')
        for name,raw in [('duplicate key','{"schema":"a","schema":"b"}'),('nonfinite','{"x":NaN}'),('float','{"x":1.0}'),('malformed','{'),('deep nesting','['*2000+']'*2000)]:
            cp.write_text(raw);run(name,ip,cp,[],'NO_ACCEPT')
    return cases

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    pilot=json.loads((ROOT/'results/pilot_7A_frozen.json').read_text());data=[('7A_recertification',{**r['instance'],'schema':'CAP-7B-instance-1','catalogue':[1<<f for f in range(r['instance']['old']['d'])]},r['certificate']['cost']) for r in pilot]
    data += [('designed',i,None) for i in designed_cases()]+[('fresh_correctness',i,None) for i in fresh_cases()]
    records=[];rows=[];tamper=[];types={};status_by_group={}
    for group,i,expected in data:
        c,m=producer.produce(i);v=checker.verify(i,c);r=ref_audit(i,c)
        if group=='7A_recertification':require(c['cost']==expected,'historical optimum drift')
        raw,raw_m=producer.produce(i,shrink=False);checker.verify(i,raw);require(raw['cost']==c['cost'] and [x['y'] for x in raw['cuts']]==[x['y'] for x in c['cuts']],'ablation changed cuts')
        metrics=dict(group=group,name=i['name'],status=c['status'],cost=c['cost'],edits=len(i['edits']),**m,**r,checker_work_units=v['work_units'],coverage_nodes=v['coverage_nodes'],certificate_bytes=len(json.dumps(c,separators=(',',':'),sort_keys=True).encode()),unshrunk_bytes=len(json.dumps(raw,separators=(',',':'),sort_keys=True).encode()),unshrunk_patch_negative_nodes=raw_m['patch_negative_nodes'],unshrunk_oracle_calls=raw_m['oracle_calls'])
        rows.append(metrics);records.append(dict(instance=i,certificate=c,unshrunk_certificate=raw));types[m['master_type']]=types.get(m['master_type'],0)+1
        status_by_group.setdefault(group,{});status_by_group[group][c['status']]=status_by_group[group].get(c['status'],0)+1
        for label,j,q in mutations(i,c):
            res=checker.outcome(j,q);require(res['status'] in ('UNKNOWN','REJECTED'),i['name']+' accepted tamper '+label);tamper.append(dict(name=i['name'],test=label,status=res['status'],reason=res['reason']))
        require(checker.outcome(i,c,1)['status']=='UNKNOWN','budget must not approve')
    # A large edit-domain structural case is analysed without exhaustive reference search.
    m=model(1,[0],[[1]],1,[]);b=model(1,[0],[],1,[]);i=inst('24 interchangeable edits',m,b,[edit('rule',[1],1) for _ in range(24)])
    c,mm=producer.produce(i);v=checker.verify(i,c);require(c['cost']==1 and c['master']['type']=='packing','large alternative example');records.append(dict(instance=i,certificate=c))
    large=dict(edit_masks=2**24,cost=c['cost'],master_type=c['master']['type'],master_search_states=mm['master_states_search'],checker_work_units=v['work_units'],cuts=len(c['cuts']),scope='analytical optimum, not exhaustive enumeration or timed comparison')
    summary=dict(scope='correctness and proof-object audit; not confirmatory or runtime benchmark',cases=len(rows),status_by_group=status_by_group,master_types=types,reference_decisions=sum(r['reference_decisions'] for r in rows),positive_monotonicity_edges=sum(r['positive_monotonicity_edges'] for r in rows),extremality_checks=sum(r['extremality_checks'] for r in rows),tamper_attempts=len(tamper),tamper_status={s:sum(r['status']==s for r in tamper) for s in ('UNKNOWN','REJECTED')},budget_exhaustion_checks=len(rows),parity=parity_audit(),sensor=sensor_audit(),counterexamples=regressions(),large_case=large,cli=cli_audit(records[0]['instance'],records[0]['certificate']),coherent_attacks=coherent_attacks(records))
    for key in ('cuts','oracle_calls','unshrunk_oracle_calls','patch_negative_nodes','unshrunk_patch_negative_nodes','anchor_implications','obstruction_implications','obstruction_literals_removed','certificate_bytes','unshrunk_bytes','master_nodes','coverage_nodes'):
        summary[key]=sum(r[key] for r in rows)
    summary['shrink_comparison']={}
    for key,other in [('patch_negative_nodes','unshrunk_patch_negative_nodes'),('certificate_bytes','unshrunk_bytes'),('oracle_calls','unshrunk_oracle_calls')]:
        summary['shrink_comparison'][key]={op:sum((r[key]<r[other] if op=='less' else r[key]>r[other] if op=='more' else r[key]==r[other]) for r in rows) for op in ('less','equal','more')}
    for n,obj in [('summary.json',summary),('certificates.json',records)]: (out/n).write_text(json.dumps(obj,sort_keys=True,indent=2)+'\n')
    for n,rs in [('cases.csv',rows),('tamper.csv',tamper)]:
        with (out/n).open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    print(json.dumps(summary,indent=2,sort_keys=True))

if __name__=='__main__':main()
