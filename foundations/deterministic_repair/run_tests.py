"""Deterministic verification of finite claims. No empirical calibration.
Usage: python run_tests.py. Do not use -O. JSON results reproducible.
"""
import json, random, copy, itertools, pathlib
from epca import (Table,antichain,member,feasible_family,boundary,decision,preservation,
                  brute_policy_family,rectangle_projection,maximal,minimal_loss)
from checker import check,check_preservation
from insurance import Spec,compile_model,audit_model,closed_form_member
from repair_cost import (profile,target_front,local_replacement,global_replacement,brute_front,
                         unary_arborescence_cost,replacement_certificate)
from repair_checker import check_replacement
from dataclasses import asdict
from transport import transport,incremental_preservation
ROOT=pathlib.Path(__file__).parent
SEED=20261130
rng=random.Random(SEED)


def save(name,d): (ROOT/name).write_text(json.dumps(d,indent=2,sort_keys=True)+'\n',encoding='utf-8')


def random_table(m,ns,h):
    goals=tuple(rng.random()<.25 for _ in range(ns))
    return Table(tuple(f'j{i}' for i in range(m)),tuple(rng.randrange(ns) for _ in range(m)),
                 ('a','b'),tuple(str(rng.randrange(2)) for _ in range(ns)),goals,
                 tuple((i,i) if goals[i] else tuple(rng.randrange(ns) for _ in range(2)) for i in range(ns)),h)


def one_step(sets,m,obs=None):
    # each input label has its own initial state; same obs unless supplied.
    fail=m; ok=m+1
    return Table(tuple(f'j{i}' for i in range(m)),tuple(range(m)),tuple(f'a{k}' for k in range(len(sets))),
                 tuple(obs or ['?']*m)+('fail','ok'),tuple([False]*(m+1)+[True]),
                 tuple(tuple(ok if x>>i&1 else fail for x in sets) for i in range(m))+
                 (tuple([fail]*len(sets)),tuple([ok]*len(sets))),1)


def sat_table(clauses,n):
    # explicit states (clause index, variable stage, satisfied); no observations of sat.
    m=len(clauses); states=list(itertools.product(range(m),range(n+1),range(2))); ids={s:i for i,s in enumerate(states)}
    rows=[]
    for i,k,sat in states:
        if k==n: rows.append((ids[(i,k,sat)],)*2);continue
        rows.append(tuple(ids[(i,k+1,int(sat or (k+1 if val else -(k+1)) in clauses[i]))] for val in (0,1)))
    return Table(tuple(f'c{i}' for i in range(m)),tuple(ids[(i,0,0)] for i in range(m)),('0','1'),
                 tuple(str(k) for i,k,sat in states),tuple(k==n and bool(sat) for i,k,sat in states),tuple(rows),n)


def verify_rejections(m,p):
    bad=copy.deepcopy(p);bad['model_sha256']='0'*64
    for b in [bad]:
        try:check(m.data(),b)
        except AssertionError:pass
        else:raise AssertionError('tamper accepted')


def main():
    assert __debug__
    counts={'seed':SEED,'random_tables':0,'subset_memberships':0,'tiny_brute_policy_comparisons':0,
            'preservation_bundles':0,'tamper_rejections':0,'sat_reductions':0,'hitting_set_reductions':0,
            'repair_rule_pairs':0,'repair_front_comparisons':0,'unary_forest_comparisons':0,
            'coupled_rectangle_comparisons':0,'insurance_models':0,'insurance_transition_audits':0,
            'insurance_memberships':0,'incremental_comparisons':0,'transported_obligations':0,'fallback_obligations':0,'local_replacement_certificates':0,'set_cover_reductions':0,'set_cover_full_restore_reductions':0,'closed_form_insurance_models':0,'closed_form_memberships':0}
    for z in range(240):
        m=random_table(rng.randint(1,5),rng.randint(2,7),rng.randint(0,4));ac=antichain(m)
        counts['random_tables']+=1
        for x in range(m.universe+1):
            p=decision(m,x); assert p['yes']==member(x,ac); assert check(m.data(),p,x,member(x,ac));counts['subset_memberships']+=1
        if z<80:
            tiny=random_table(rng.randint(1,3),rng.randint(2,4),rng.randint(0,2))
            assert antichain(tiny)==brute_policy_family(tiny);counts['tiny_brute_policy_comparisons']+=1
        m1=random_table(len(m.labels),len(m.obs),m.horizon)
        q=preservation(m,m1);assert check_preservation(m.data(),m1.data(),q)
        expected=set(feasible_family(ac,m.universe))<=set(feasible_family(antichain(m1),m1.universe))
        assert expected==q['preserves'];counts['preservation_bundles']+=1
        q2,stats=incremental_preservation(m,m1);assert q2['preserves']==expected and check_preservation(m.data(),m1.data(),q2)
        counts['incremental_comparisons']+=1;counts['transported_obligations']+=stats['transported'];counts['fallback_obligations']+=stats['fallback']
        # Identity transport cannot fail for a valid witness.
        for x in ac:assert transport(m,m,decision(m,x))['status']=='PROVED'
    # SAT -> explicit scenario table, no informative observations.
    for _ in range(150):
        n=rng.randint(1,5);clauses=[tuple(rng.choice((-1,1))*rng.randint(1,n) for _ in range(rng.randint(1,3))) for _ in range(rng.randint(1,7))]
        sat=any(all(any(bits[abs(lit)-1]==(lit>0) for lit in clause) for clause in clauses) for bits in itertools.product((False,True),repeat=n))
        m=sat_table(clauses,n);p=decision(m,m.universe)
        assert p['yes']==sat and check(m.data(),p,expected=sat);counts['sat_reductions']+=1
    # Minimum lost family in a one-step system encodes Hitting Set.
    for _ in range(120):
        n=rng.randint(1,6);U=(1<<n)-1;es=[rng.randint(1,U) for _ in range(rng.randint(1,6))]
        a0=(U,);a1=antichain(one_step([U^x for x in es],n));lost=boundary(a1,U)
        hs=[x for x in range(1,U+1) if all(x&e for e in es)]
        assert min(x.bit_count() for x in lost)==min(x.bit_count() for x in hs)
        assert minimal_loss(a0,a1) in lost;counts['hitting_set_reductions']+=1
    # Cost-time dominance and exact local/global equivalence, including zero costs.
    for _ in range(300):
        n=rng.randint(1,4);U=(1<<n)-1
        def rules():return tuple((rng.randint(0,U),rng.randrange(n),rng.randint(0,3),rng.randint(0,3)) for _ in range(rng.randint(0,8)))
        r0=rules();r1=rules();protected=rng.randint(0,U)
        ok=local_replacement(n,r0,r1,protected) is None
        assert ok==global_replacement(n,r0,r1,protected);counts['repair_rule_pairs']+=1
        cert=replacement_certificate(n,r0,r1,protected);assert (cert is not None)==ok
        if cert is not None:
            assert check_replacement(n,r0,r1,protected,cert);counts['local_replacement_certificates']+=1
        initial=rng.randint(0,U);dp=profile(n,r0,initial)
        for target in range(U+1):
            assert target_front(dp,target)==brute_front(n,r0,initial,target);counts['repair_front_comparisons']+=1
    for _ in range(160):
        n=rng.randint(1,5);initial=rng.randrange(1<<n);U=(1<<n)-1
        rr=tuple((rng.choice([0]+[1<<i for i in range(n)]),rng.randrange(n),rng.randint(0,4),1) for _ in range(rng.randint(0,12)))
        front=target_front(profile(n,rr,initial),U)
        assert unary_arborescence_cost(n,rr,initial)==(min(c for c,t in front) if front else None);counts['unary_forest_comparisons']+=1
    # Set Cover -> one old rule, new rules arity <=2. The old rule's
    # duration bound is the number of components, so only cost is binding.
    # Optional t->set rules allow full restoration AFTER the conjunction gate.
    for _ in range(120):
        ne,ns=rng.randint(1,4),rng.randint(1,5);E=(1<<ne)-1
        sets=[rng.randint(1,E) for _ in range(ns)];K=rng.randint(0,ns)
        goal=any(len(indices)<=K and __import__('functools').reduce(int.__or__,(sets[i] for i in indices),0)==E
                 for r in range(ns+1) for indices in itertools.combinations(range(ns),r))
        # root=0, set tokens 1..ns, elements ns+1..ns+ne, conjunction chain.
        elem=[ns+1+j for j in range(ne)];nv=ns+1+ne;rr=[]
        for i,x in enumerate(sets):
            s=i+1;rr.append((1,s,1,1))
            for j,e in enumerate(elem):
                if x>>j&1:rr.append((1<<s,e,0,1))
        last=elem[0]
        for e in elem[1:]:rr.append(((1<<last)|(1<<e),nv,0,1));last=nv;nv+=1
        old=((1,last,K,nv),)
        cert=replacement_certificate(nv,old,tuple(rr));assert (cert is not None)==goal
        if cert:assert check_replacement(nv,old,rr,0,cert)
        counts['set_cover_reductions']+=1
        # Late zero-cost recovery of all set tokens after final gate reached.
        rr=tuple(rr+[(1<<last,i+1,0,1) for i in range(ns)])
        front=target_front(profile(nv,rr,1),(1<<nv)-1)
        assert any(c<=K for c,t in front)==goal
        counts['set_cover_full_restore_reductions']+=1
    # Coupled evidence: projection for every nonempty world set, independently
    # compare to querying rectangular masks on original pair model.
    for _ in range(160):
        w,j=rng.randint(1,3),rng.randint(1,3);U=(1<<(w*j))-1
        m=one_step([rng.randint(0,U) for _ in range(rng.randint(1,4))],w*j,
                   [str(rng.randrange(2)) for _ in range(w*j)])
        ac=antichain(m)
        for worlds in range(1,1<<w):
            pr=rectangle_projection(ac,w,j,worlds)
            for dem in range(1<<j):
                rect=sum(dem<<(a*j) for a in range(w) if worlds>>a&1)
                p=decision(m,rect);assert p['yes']==member(dem,pr);assert check(m.data(),p,rect,p['yes']);counts['coupled_rectangle_comparisons']+=1
    # Counterexample: per-world exact preservation but loss of a common policy.
    w0=one_step([3,3],2);w1=one_step([1,2],2)
    assert all(decision(w0,1<<i)['yes'] and decision(w1,1<<i)['yes'] for i in (0,1))
    assert decision(w0,3)['yes'] and not decision(w1,3)['yes']
    # Strict separation: all rectangular queries preserved; arbitrary pair support not.
    diag0=one_step([9],4);diag1=one_step([1,8],4)
    a0,a1=antichain(diag0),antichain(diag1)
    assert not member(9,a1)
    for w in (1,2,3): assert rectangle_projection(a0,2,2,w)==rectangle_projection(a1,2,2,w)
    # Failed policy transport does not imply capability loss.
    t0=one_step([3,0],2);t1=one_step([0,3],2)
    assert transport(t0,t1,decision(t0,3))['status']=='UNKNOWN'
    q,st=incremental_preservation(t0,t1);assert q['preserves'] and st['fallback']==1
    assert check_preservation(t0.data(),t1.data(),q)
    # Observation refinement with explicit coarsening map.
    t0=one_step([3,0],2);t1=one_step([3,0],2,['x','y'])
    assert transport(t0,t1,decision(t0,3),{'x':'?','y':'?'})['status']=='PROVED'
    # Marginal bounds overly conservative but same-world pair proves preservation.
    paired=[(1,1),(2,2)]
    inner0=paired[0][0]&paired[1][0];upper0=paired[0][0]|paired[1][0]
    inner1=paired[0][1]&paired[1][1];upper1=paired[0][1]|paired[1][1]
    assert upper0&~inner1==3 and all(a&~b==0 for a,b in paired)
    # Higher-order loss; every set up to k remains feasible, but all larger are lost.
    for n in range(2,7):
        U=(1<<n)-1
        for k in range(1,n):
            ac=antichain(one_step([m for m in range(1<<n) if m.bit_count()==k],n))
            assert all(member(x,ac)==(x.bit_count()<=k) for x in range(1<<n))
    # Repair vector cost coupling: min cost and min duration separately are insufficient.
    r0=((1,1,2,2),);r1=((1,1,1,3),(1,1,3,1))
    assert local_replacement(2,r0,r1) is not None
    # Positive replacement via macro, equal total resource and time.
    a=((1,2,2,3),);b=((1,1,1,1),(2,2,1,2))
    cert=replacement_certificate(3,a,b);assert check_replacement(3,a,b,0,cert)
    save('local_replacement_example.json',{'n':3,'old':a,'new':b,'protected':0,'certificate':cert})
    q=copy.deepcopy(cert);q['plans']=[(1,0)]
    try:check_replacement(3,a,b,0,q)
    except AssertionError:counts['tamper_rejections']+=1
    else:raise AssertionError('invalid macro accepted')
    # Exact budget/capacity/information formula, including initial rule occupancy.
    # Separate seed so additions here do not silently change other samples.
    ir=random.Random(SEED+1)
    for _ in range(220):
        n=ir.randint(1,4);cap=ir.randint(0,n)
        initial=ir.choice([x for x in range(1<<n) if x.bit_count()<=cap])
        spec=Spec(n,cap,ir.randint(0,8),ir.randint(0,8),ir.choice(['full','hidden','parity']),ir.choice([False,True]),ir.randint(0,3),initial)
        m,states=compile_model(spec);ac=antichain(m)
        for x in range(m.universe+1):
            assert member(x,ac)==closed_form_member(spec,x);counts['closed_form_memberships']+=1
        counts['closed_form_insurance_models']+=1
    # Insurance cases, all exact subsets checked and declarative transition audit.
    cases={
        'flexible':Spec(), 'capacity_2':Spec(capacity=2),
        'hidden':Spec(sensor='hidden'), 'parity':Spec(sensor='parity'),
        'diagnosis_tight':Spec(horizon=8,sensor='hidden',diagnose=True),
        'diagnosis_slack':Spec(budget=7,horizon=8,sensor='hidden',diagnose=True),
        'insufficient_budget':Spec(budget=1),
        'preinstalled':Spec(budget=2,horizon=3,initial_rules=15),
        'preinstalled_hidden':Spec(budget=2,horizon=3,initial_rules=15,sensor='hidden'),
    }
    expected_sizes={'flexible':4,'capacity_2':2,'hidden':1,'parity':2,'diagnosis_tight':3,
                    'diagnosis_slack':4,'insufficient_budget':0,'preinstalled':4,'preinstalled_hidden':1}
    results={}; models={}
    for name,spec in cases.items():
        m,states=compile_model(spec);models[name]=m;ac=antichain(m);a=audit_model(spec,m,states)
        counts['insurance_models']+=1;counts['insurance_transition_audits']+=a
        for x in range(m.universe+1):
            p=decision(m,x);assert p['yes']==member(x,ac)==closed_form_member(spec,x);assert check(m.data(),p,x,p['yes']);counts['insurance_memberships']+=1
        assert max(x.bit_count() for x in ac)==expected_sizes[name]
        results[name]={'spec':asdict(spec),'states':len(states),'transition_checks':a,'maxima':ac,'minimal_incompatible':boundary(ac,m.universe),
                       'marginal_count':sum(member(1<<i,ac) for i in range(spec.n)),
                       'family_count_including_empty':len(feasible_family(ac,m.universe)), 'model_sha256':m.digest()}
    b,a=models['flexible'],models['capacity_2'];c=preservation(b,a);assert not c['preserves'];assert c['loss'].bit_count()==3
    assert check_preservation(b.data(),a.data(),c);counts['preservation_bundles']+=1
    save('insurance_before.json',b.data());save('insurance_after.json',a.data());save('loss_certificate.json',c)
    # Preserve reverse direction; checked against negative boundary in pre-model.
    c1=preservation(a,b);assert c1['preserves'];assert check_preservation(a.data(),b.data(),c1);counts['preservation_bundles']+=1
    save('preservation_certificate.json',c1)
    q,stats=incremental_preservation(a,b);assert q['preserves'] and check_preservation(a.data(),b.data(),q)
    save('transported_preservation_certificate.json',q)
    results['capacity_2_to_flexible_transport']=stats
    # Adversarial mutations of proof payload, mask, completeness, binding, rank.
    bads=[]
    q=copy.deepcopy(c);q['after_refutation']['nodes'][q['after_refutation']['root']['proof']]['actions'].pop('0');bads.append((b,a,q))
    q=copy.deepcopy(c);q['loss']^=1;bads.append((b,a,q))
    q=copy.deepcopy(c);q['before_sha256']='0'*64;bads.append((b,a,q))
    q=copy.deepcopy(c1);q['before_exclusions']=[];bads.append((a,b,q))
    q=copy.deepcopy(c1);q['after_witnesses'].pop();bads.append((a,b,q))
    q=copy.deepcopy(c);p=q['after_refutation'];ref=p['root']['proof'];p['nodes'][ref]['actions']['0']['proof']=ref;bads.append((b,a,q))
    for m0,m1,q in bads:
        try:check_preservation(m0.data(),m1.data(),q)
        except (AssertionError,KeyError):counts['tamper_rejections']+=1
        else:raise AssertionError('tamper accepted')
    save('results.json',{'status':'PASS','counts':counts,'insurance':results,'minimal_lost_set_mask':c['loss'],
                         'coupling_counterexample':{'pointwise_preservation':True,'robust_preservation':False},
                         'resource_vector_counterexample':{'before':[[2,2]],'after':[[1,3],[3,1]]},
                         'scope':'Synthetic finite models only; no empirical calibration or native software mutation.'})
    print(json.dumps(counts,sort_keys=True));print('PASS')
if __name__=='__main__':main()
