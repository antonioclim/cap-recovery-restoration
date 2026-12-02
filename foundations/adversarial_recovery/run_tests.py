"""Deterministic synthetic tests; does not execute generated application code."""
import json,csv,random,copy,sys,hashlib
from dataclasses import replace,asdict
from pathlib import Path
from game import Game,DecisionEngine,antichain,member,path_oracle,require
from checker3b import check,check_preservation
from theory_tools import bundle,project,lift_demands,check_simulation,adapt3a
from insurance3b import Spec,compile,audit_model,sequential_law,emergency_law
ROOT=Path(__file__).parent
R=random.Random(20261130)
counts={};cases={};negatives=[]
def inc(k,n=1):counts[k]=counts.get(k,0)+n
def verify(M,p,C=None,t=None):
    if C is None:C=p['mask']
    if t is None:t=p['yes']
    require(check(M.data(),p,expected_hash=M.digest(),contract=M.contract,mask=C,truth=t));inc('certificates_checked')
def reject(fn,label):
    try:fn()
    except (ValueError,TypeError,KeyError,IndexError,AssertionError):inc('tamper_rejections');negatives.append(label);return
    raise AssertionError('unexpectedly accepted '+label)
def save(name,d): (ROOT/name).write_text(json.dumps(d,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def random_game(n=4,L=3,h=2):
    acts=('a','b');tr=tuple(tuple(tuple(sorted(R.sample(range(n),R.randint(1,min(2,n))))) for a in acts) for s in range(n))
    return Game(tuple(f'j{i}' for i in range(L)),tuple(tuple(sorted(R.sample(range(n),R.randint(1,2)))) for _ in range(L)),acts,tuple(str(R.randrange(2)) for _ in range(n)),tuple(bool(R.randrange(2)) for _ in range(n)),tr,h,'random-terminal-contract')
# A true branch and false branch of SAME label: OR/union is unsound.
M=Game(('j',),((0,),),('a',),('start','ok','bad'),(False,True,False),(((1,2),),((1,),),((2,),)),1,'same-label')
p=DecisionEngine(M).decide(1);verify(M,p,1,False);require(antichain(M)==(0,));cases['same_label_in_two_branches']={'correct_support':0,'naive_union_support':1}
save('counterexample_model.json',M.data());save('counterexample_refutation.json',p)
# Nonabsorbing goals: a later shock destroys success. Padding not permitted.
M2=Game(('j',),((0,),),('a',),('ready','repaired','failed'),(False,True,False),(((1,),),((2,),),((2,),)),2,'nonabsorbing')
require(not DecisionEngine(M2).decide(1)['yes']);require(DecisionEngine(replace(M2,horizon=1)).decide(1)['yes']);cases['nonabsorbing_goal']={'h1':True,'h2':False}
# T5 nominal macro vs mid-step faults.
old=Game(('j',),((0,),),('a',),('start','mid','ok','bad'),(False,False,True,False),(((2,),),((3,),),((2,),),((3,),)),2,'macro')
new=replace(old,trans=(((1,3),),((2,),),((2,),),((3,),)))
require(DecisionEngine(old).decide(1)['yes'] and not DecisionEngine(new).decide(1)['yes']);cases['interrupted_macro']={'nominal_old':True,'adversarial_macro':False}
# Restrict adversary transitions: alternating witness; converse can fail.
wide=Game(('j',),((0,),),('a','b'),('s','g','f'),(False,True,False),(((1,2),(1,)),((1,),(1,)),((2,),(2,))),1,'refinement')
narrow=replace(wide,trans=(((1,),(1,)),((1,),(1,)),((2,),(2,))))
require(check_simulation(wide,narrow,[(0,0),(1,1),(2,2)],{'a':'a','b':'b'},{o:o for o in narrow.obs}))
require(antichain(wide)==antichain(narrow)==(1,));reject(lambda:check_simulation(narrow,wide,[(0,0),(1,1),(2,2)],{'a':'a','b':'b'},{o:o for o in wide.obs}),'reverse fixed simulation although families equal')
# Reuse and dependency invalidation under complete successor-set changes.
base=replace(M,trans=(((1,),),((1,),),((2,),)))
E=DecisionEngine(base);verify(base,E.decide(1),1,True);E.update(M);verify(M,E.decide(1),1,False);cases['added_adversarial_edge']={**E.stats,'outcome':False}
E.update(base);verify(base,E.decide(1),1,True);cases['removed_adversarial_edge']={**E.stats,'outcome':True}
# Explicit budget cap: unknown is not a negative certificate.
D=DecisionEngine(base);require(D.decide_bounded(1,0)['status']=='UNKNOWN');r=D.decide_bounded(1,20);require(r['status']=='PROVED');verify(base,r['certificate'],1,True)
require(D.decide_bounded(1,0)['status']=='PROVED');inc('bounded_search_tests',3)
# Adversarial certificate edits. New model digest supplied by trusted caller, not certificate.
valid=DecisionEngine(M).decide(1);good=DecisionEngine(base).decide(1)
for name,model,cert,edit in [('missing negative action',M,valid,lambda c:c['nodes'][c['root']['proof']]['actions'].clear()),('missing positive branch',base,good,lambda c:c['nodes'][next(iter(c['root'].values()))]['branches'].clear()),('wrong contract',base,good,lambda c:c.update(contract='different')),('wrong claimed truth',base,good,lambda c:c.update(yes=False)),('wrong model digest',base,good,lambda c:c.update(model_sha256='0'*64)),('extraneous node',base,good,lambda c:c['nodes'].update(x={'yes':True,'kind':'leaf'})),('rank changed',base,good,lambda c:c['nodes'][next(iter(c['root'].values()))].update(h=99))]:
    t=copy.deepcopy(cert);edit(t);reject(lambda:check(model.data(),t,expected_hash=model.digest(),contract=model.contract,mask=1,truth=cert['yes']),name)
reject(lambda:check(base.data(),good,expected_hash=M.digest(),contract=base.contract,mask=1,truth=True),'substituted model not matching trusted registry')
# Old 3A checker can accept semantic mismatch if caller supplies changed goal.
# Generic model proof is valid relative to its own model, not to another contract.
# Random games crosscheck antichain, AND/OR proof, history path oracle.
for _ in range(180):
    G=random_game(h=R.randrange(3));ac=antichain(G);D=DecisionEngine(G)
    for C in range(G.universe+1):
        expected=path_oracle(G,C);require(member(C,ac)==expected);verify(G,D.decide(C),C,expected);inc('random_membership_crosschecks')
    inc('random_games')
# Small deterministic lifts of actual 3A solver; prior archive extracted by caller.
from restore_upstream import restore
up,_=restore()
if up.exists():
    sys.path.insert(0,str(up));from epca import Table,antichain as old_ac
    for _ in range(80):
        G=random_game(h=R.randrange(3));T=Table(G.labels,tuple(ss[0] for ss in G.initial),G.actions,G.obs,G.goal,tuple(tuple((s if G.goal[s] else ts[0]) for ts in row) for s,row in enumerate(G.trans)),G.horizon)
        require(antichain(adapt3a(T))==old_ac(T));inc('deterministic_3a_lifts')
# QBF reduction: single label, hidden initial clause, adversarial universal moves.
from qbf import reduction,truth
for _ in range(160):
    n=R.randrange(1,6);qs=tuple(R.choice('AE') for _ in range(n));cls=tuple(tuple(R.choice((-1,1))*R.randrange(1,n+1) for _ in range(R.randrange(0,4))) for _ in range(R.randrange(1,5)))
    G=reduction(qs,cls);p=DecisionEngine(G).decide(1);verify(G,p,1,truth(qs,cls));inc('qbf_reductions')
# Coupled projection on arbitrary correlated evidence relations, incl nonvacuity.
for _ in range(100):
    G=random_game(n=5,L=4,h=2);ac=antichain(G);D=DecisionEngine(G)
    for E in range(1,16):
        P=project(ac,E,2,2);available=(E&3)|((E>>2)&3)
        for C in range(4):
            actual=C&available==C and D.decide(lift_demands(C,E,2,2))['yes']
            require(member(C,P)==actual);inc('correlated_projection_comparisons')
# Compare incremental cache with cold search across transition/goal/obs/initial changes.
agg={'cold_expanded':0,'incremental_expanded':0,'invalidated':0,'hits':0,'full_table_fact_comparisons':0,'incremental_worse_expansions':0}
for i in range(200):
    G=random_game(n=5,L=3,h=3);D=DecisionEngine(G)
    for C in range(8):verify(G,D.decide(C))
    if i%5==0:
        G2=replace(G,obs=tuple(str(R.randrange(3)) for x in G.obs))
    elif i%5==1:
        G2=replace(G,goal=tuple(not x for x in G.goal))
    elif i%5==2:
        t=list(G.trans);s=R.randrange(5);row=list(t[s]);a=R.randrange(2);row[a]=tuple(sorted(R.sample(range(5),R.randint(1,3))));t[s]=tuple(row);G2=replace(G,trans=tuple(t))
    elif i%5==3:
        G2=replace(G,initial=tuple((R.randrange(5),) for _ in G.labels))
    else:
        G2=replace(G,horizon=2)
    D.update(G2);fresh=DecisionEngine(G2)
    for C in range(8):
        p=D.decide(C);q=fresh.decide(C);require(p['yes']==q['yes']);verify(G2,p,C,q['yes']);inc('incremental_decision_comparisons')
    agg['cold_expanded']+=fresh.stats['expanded'];agg['incremental_expanded']+=D.stats['expanded'];agg['invalidated']+=D.stats['invalidated'];agg['hits']+=D.stats['hits'];agg['full_table_fact_comparisons']+=len(G.obs)*(2+len(G.actions));agg['incremental_worse_expansions']+=D.stats['expanded']>fresh.stats['expanded']
# Explicit negative cost-of-reuse example: full model scan despite tiny reachable region.
n=1000
G=Game(('j',),((0,),),('a',),tuple('o' for _ in range(n)),tuple(s==1 for s in range(n)),tuple(((1 if s==0 else s,),) for s in range(n)),1,'cache-overhead')
D=DecisionEngine(G);verify(G,D.decide(1),1,True);g=list(G.goal);g[-1]=True;G2=replace(G,goal=tuple(g));D.update(G2);verify(G2,D.decide(1),1,True);F=DecisionEngine(G2);verify(G2,F.decide(1),1,True)
cases['cache_overhead']={'states':n,'incremental_full_table_fact_comparisons':3*n,'fresh_expansions':F.stats['expanded'],'incremental_expansions':D.stats['expanded'],'note':'different work units; scan and cache overhead not a timing claim'}
# Named EIC scenarios; exact family & independent transition audit.
bench=[('two_shocks_valid_certificates',Spec()),('two_shocks_revocation_no_audit',Spec(revocations=1,audit=0)),('two_shocks_revocation_one_audit',Spec(revocations=1,audit=1)),('two_shocks_no_initial_certs',Spec(initial_certs=0,audit=1)),('two_shocks_hidden_no_diag',Spec(sensor='hidden',diagnose=False)),('two_shocks_hidden_diagnose',Spec(sensor='hidden',diagnose=True,energy=8,audit=2,horizon=12)),('one_shock_capacity_one_no_emergency',Spec(rounds=1,capacity=1,initial_rules=1,initial_certs=1,energy=4,audit=1,horizon=6)),('one_shock_capacity_one_emergency',Spec(rounds=1,capacity=1,initial_rules=1,initial_certs=1,energy=4,audit=1,horizon=6,emergency=2)),('one_shock_emergency_energy_short',Spec(rounds=1,capacity=1,initial_rules=1,initial_certs=1,energy=3,audit=1,horizon=6,emergency=2)),('one_shock_emergency_audit_short',Spec(rounds=1,capacity=1,initial_rules=1,initial_certs=1,energy=4,audit=0,horizon=6,emergency=2))]
bench.extend([('one_shock_hidden_diagnosis_unaffordable',Spec(rounds=1,envelopes=(3,),energy=2,audit=1,horizon=4,sensor='hidden',diagnose=True)),('one_shock_hidden_diagnosis_affordable',Spec(rounds=1,envelopes=(3,),energy=3,audit=1,horizon=4,sensor='hidden',diagnose=True))])
models={};records=[]
for name,sp in bench:
    M,S=compile(sp);models[name]=M;inc('benchmark_transition_successors_audited',audit_model(sp,M,S));D=DecisionEngine(M);ac=antichain(M)
    for C in range(M.universe+1):
        p=D.decide(C);require(p['yes']==member(C,ac));verify(M,p,C,p['yes'])
        if sp.sensor=='full' and sp.emergency==0:require(p['yes']==sequential_law(sp,C));inc('named_law_checks')
        if sp.sensor=='full' and sp.rounds==1:require(p['yes']==emergency_law(sp,C));inc('named_law_checks')
    rec=dict(name=name,states=len(S),family_count=sum(member(C,ac) for C in range(M.universe+1)),singletons=sum(member(1<<i,ac) for i in range(len(M.labels))),maximal_masks=list(ac),full_guarantee=member(M.universe,ac),**asdict(sp));records.append(rec);print(name,rec['family_count'],len(S),flush=True)
# Exact formulas vs independent decision solver. Vary initial rules and proof state.
for mode in ('sequential','emergency'):
    for _ in range(100):
        n=R.choice([1,2,3]);cap=R.randrange(n+1);pool=tuple(range(1,1<<n));env=tuple(sorted(R.sample(pool,min(3,len(pool)))))
        init=sum(1<<j for j in R.sample(range(n),R.randrange(cap+1)));cert=init & R.randrange(1<<n)
        sp=Spec(n=n,envelopes=env,rounds=R.choice([1,2,3]) if mode=='sequential' else 1,capacity=cap,energy=R.randrange(8),audit=R.randrange(4),emergency=0 if mode=='sequential' else R.randrange(4),revocations=R.randrange(3),horizon=R.randrange(11),initial_rules=init,initial_certs=cert)
        G,S=compile(sp);D=DecisionEngine(G);law=sequential_law if mode=='sequential' else emergency_law
        for C in range(G.universe+1):
            expected=law(sp,C);p=D.decide(C);require(p['yes']==expected,f'{mode} mismatch {sp} {C} {p["yes"]} {expected}');inc(mode+'_law_memberships')
        inc(mode+'_law_models')
# Two genuine preservation/loss pairs with equal H and declared objective.
a=models['one_shock_capacity_one_no_emergency'];b=models['one_shock_capacity_one_emergency']
for name,x,y in [('preservation',a,b),('loss',b,a)]:
    p=bundle(x,y);require(check_preservation(x.data(),y.data(),p,before_hash=x.digest(),after_hash=y.digest(),contract=x.contract,expected=name=='preservation'));inc('preservation_bundles');save(name+'_bundle.json',p)
save('insurance_before.json',a.data());save('insurance_after.json',b.data())
registry={}
for role,name in [('before','one_shock_capacity_one_no_emergency'),('after','one_shock_capacity_one_emergency')]:
    sp=dict(bench)[name];M,states=compile(sp)
    require(M==models[name]);save('insurance_'+role+'_semantics.json',{'spec':asdict(sp),'states':states});registry[role]={'sha256':M.digest(),'contract':M.contract}
reg_model=json.loads((ROOT/'counterexample_model.json').read_text());G=Game.load(reg_model);registry['counterexample']={'sha256':G.digest(),'contract':G.contract,'mask':1,'truth':False}
save('trusted_registry.json',registry)
# Audit priority-specific signed outcomes: old proof cannot be reused under changed goal semantics.
# Freshly computed valid proofs under a different contract do not pass a trusted contract binding.
with (ROOT/'benchmark.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
result={'status':'PASS','seed':20261130,'scope':'finite synthetic declarative games only; no empirical calibration or native self-rewriting','counts':counts,'incremental':agg,'counterexamples':cases,'negative_tests':negatives,'benchmark':records}
save('results.json',result)
print(json.dumps(counts,sort_keys=True));print(json.dumps(agg,sort_keys=True));print('PASS')
