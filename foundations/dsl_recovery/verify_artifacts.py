"""Independent finite evidence audit: no policy search or native execution.
The caller must authenticate/pin the registry externally for real admission.
The supplied registry is a demonstration, not a signature or source-fidelity proof.
"""
import argparse,csv,json,hashlib,itertools
from pathlib import Path
from dsl import need,CONTRACT,CONTRACT_SHA,NAMES,FUNCTIONAL,canonical,digest,validate,check_programs,rule_mask,rule_capacity,file_hash
from native import source
from upstream import load,ROOT
load()
from insurance3b import Spec,compile as compile_game,audit_model,emergency_law
from game import Game
from checker3b import check,check_preservation

def read(p):
    p=Path(p);need(p.stat().st_size<=100_000_000,'record too large')
    def unique(items):
        d={}
        for k,v in items:need(k not in d,'duplicate key');d[k]=v
        return d
    return json.loads(p.read_text(encoding='utf-8'),object_pairs_hook=unique)
def spec(d):return Spec(**{**d,'envelopes':tuple(d['envelopes'])})
def alternate(p):
    """Independent table composition; rotation via binary-string slicing."""
    v=tuple(range(16))
    for op,a in p['code']:
        if op=='add':f=tuple((x+a)%16 for x in range(16))
        elif op=='xor':f=tuple(sum((int(b)!=int(c))*(2**(3-i)) for i,(b,c) in enumerate(zip(f'{x:04b}',f'{a:04b}'))) for x in range(16))
        elif op=='and':f=tuple(sum((int(b)*int(c))*(2**(3-i)) for i,(b,c) in enumerate(zip(f'{x:04b}',f'{a:04b}'))) for x in range(16))
        elif op=='rol':f=tuple(int(f'{x:04b}'[a:]+f'{x:04b}'[:a],2) for x in range(16))
        elif op=='lut':f=tuple(a)
        else:raise ValueError('invalid opcode')
        v=tuple(f[x] for x in v)
    return v

def verify(directory,registry):
    d=Path(directory);r=read(registry);need(read(d/'contract.json')==CONTRACT)
    known={};builds=read(d/'native_builds.json')
    for b in builds:
        p=b['program'];bind=b['binding'];need(tuple(b['native_outputs'])==validate(p)==alternate(p),'native output record inconsistent')
        need(bind['dsl_sha256']==digest(p) and bind['source_sha256']==hashlib.sha256(source(p).encode()).hexdigest(),'source binding mismatch')
        need(len(bind['binary_sha256'])==64 and b['binary_bytes']>0);known[tuple(bind[k] for k in ('dsl_sha256','source_sha256','binary_sha256'))]=p
    expected_cases={'base','candidate_0','candidate_1','candidate_2','joint_before','joint_after','ship_1','ship_3','ship_4','ship_5','evidence_0','evidence_1','minimum_insurance','hidden_diagnosis'}
    need(set(r)==expected_cases,'incomplete model registry');models={};state_map={};records={};edges=0
    for name,pin in r.items():
        f=d/(name+'.json');z=read(f);sp=spec(z['spec']);p=z['programs'];need(file_hash(f)==pin['record_sha256'] and pin['contract_sha256']==z['contract_sha256']==CONTRACT_SHA,'record binding mismatch')
        check_programs(p,sp.capacity);need(rule_mask(p['R'])==sp.initial_rules and rule_capacity(p['R'])==sp.capacity)
        need(z['version_sha256']=={k:digest(p[k]) for k in NAMES})
        for k in NAMES:
            bind=z['initial_native_bindings'][k];key=tuple(bind[x] for x in ('dsl_sha256','source_sha256','binary_sha256'));need(known.get(key)==p[k],'native binding not in execution records')
        ce=z['initial_certificates'];need(set(ce)=={str(i) for i in range(sp.n) if sp.initial_certs&(1<<i)},'certificate mask mismatch')
        for i,c in ce.items():
            v={'contract':CONTRACT_SHA,'rule':int(i),'predicate':'R(i)=1; support i permits G rebuild; G(6)=7 permits P rebuild','G':digest(p['G']),'P':digest(p['P'])};need(c=={'payload':v,'sha256':digest(v)})
        M=Game.load(z['model']);need(M.digest()==z['model_sha256']==pin['model_sha256'],'model binding mismatch');S=[tuple(s) if s is not None else None for s in z['states']];n=audit_model(sp,M,S);need(n==z['audited_successors']);edges+=n;models[name]=M;state_map[name]=S;records[name]=z
    pairs=[('candidate_0_proof','base','candidate_0',True),('candidate_1_proof','base','candidate_1',True),('candidate_2_proof','base','candidate_2',False),('joint_loss_proof','joint_before','joint_after',False),('ship_1_proof','base','ship_1',True),('ship_3_proof','ship_1','ship_3',True),('ship_4_proof','ship_3','ship_4',True),('ship_5_proof','ship_4','ship_5',True)]
    for f,a,b,t in pairs:
        x,y=models[a],models[b];p=read(d/(f+'.json'));need(check_preservation(x.data(),y.data(),p,before_hash=x.digest(),after_hash=y.digest(),contract=x.contract,expected=t))
    individual=[('safe_recovery_certificate','candidate_1',7,True),('ship_final_recovery_proof','ship_5',7,True),('joint_before_recovery_proof','joint_before',3,True),('joint_after_singleton_1_proof','joint_after',1,True),('joint_after_singleton_2_proof','joint_after',2,True),('evidence_0_proof','evidence_0',7,False),('evidence_1_proof','evidence_1',7,True),('minimum_insurance_proof','minimum_insurance',7,True),('hidden_diagnosis_proof','hidden_diagnosis',7,True)]
    for f,a,m,t in individual:
        M=models[a];need(check(M.data(),read(d/(f+'.json')),expected_hash=M.digest(),contract=M.contract,mask=m,truth=t))
    inverse=read(d/'inverse_certificates.json');invrows=list(csv.DictReader((d/'inverse_design.csv').open()));need(len(inverse)==len(invrows)==48)
    expected={(c,m,e,a) for c in range(3) for m in range(4) if m.bit_count()<=c for e in range(3) for a in range(2)};seen=set();feasible=[];inv_edges=0
    for row,z in zip(invrows,inverse):
        sp=spec(z['spec']);c,m,e,a=(int(row[k]) for k in ('capacity','initial_rules','emergency','audit'));need((c,m,e,a) in expected-seen);seen.add((c,m,e,a));need((c,m,e,a)==(sp.capacity,sp.initial_rules,sp.emergency,sp.audit));need(sp.initial_certs==m and sp.energy==3 and sp.horizon==5 and sp.rounds==1 and sp.envelopes==(1,2,3) and sp.sensor=='full' and sp.revocations==0 and not sp.diagnose)
        cost=3*c+m.bit_count()+e+2*a;need(int(row['cost'])==cost);t=emergency_law(sp,7);need(row['feasible']==str(t));M,S=compile_game(sp);need(M.digest()==z['model_sha256']);inv_edges+=audit_model(sp,M,S);need(check(M.data(),z['proof'],expected_hash=M.digest(),contract=M.contract,mask=7,truth=t))
        if t:feasible.append((cost,c,m,e,a))
    need(seen==expected and min(feasible)==(6,1,0,1,1))
    # Check each exported trace against the pinned model. Records are evidence logs,
    # not a proof of native execution; rerun experiment.py for that.
    tags={'greedy_failure':'candidate_2','safe_recovery':'candidate_1','joint_before':'joint_before','joint_after_1':'joint_after','joint_after_2':'joint_after','joint_capacity_rejection':'joint_after','ship_final':'ship_5','evidence_extinction':'evidence_0','evidence_restored':'evidence_1','minimum_insurance':'minimum_insurance','hidden_diagnosis':'hidden_diagnosis'}
    trace=read(d/'runtime_trace.json');paths=read(d/'runtime_paths.json');result=read(d/'results.json')
    for t in trace:
        M=models[tags[t['tag']]];need(t['to'] in M.trans[t['from']][M.actions.index(t['action'])] and t['observation']==M.obs[t['to']],'trace inconsistency')
    faults=repairs=0
    for p in paths:
        tag=tags[p['tag']];M=models[tag];S=state_map[tag];s=tuple(p['terminal']) if p['terminal'] is not None else None;need(M.goal[S.index(s)] is (not p.get('failed',False)))
        ff=[e for e in p['events'] if e['event']=='physical_fault'];gg=[e for e in p['events'] if e['event']=='reconstructed'];faults+=len(ff);repairs+=len(gg)
        need(all(e['G_absent'] and e['P_absent'] for e in ff));
        for e in gg:
            key=tuple(e['binding'][x] for x in ('dsl_sha256','source_sha256','binary_sha256'));need(key in known and e['dsl_sha256']==records[tag]['version_sha256'][e['component']]);need(known[key]==records[tag]['programs'][e['component']])
        for e in p['events']:
            if e['event']=='certificate_issued':need(e['sha256']==digest(e['payload']) and e['payload']['contract']==CONTRACT_SHA)
        if not p.get('failed',False):need(len(ff)==records[tag]['spec']['rounds'] and len(gg)==2*len(ff))
    need(len(builds)==result['native_stats']['compiles'] and len(trace)==result['replay']['transitions'] and len(paths)==result['replay']['paths'])
    # Bind exported generated C sources to their validated DSL files.
    count_sources=0
    for f in (d/'sources').glob('*/*.json'):
        p=read(f);validate(p);need(f.with_suffix('.c').read_bytes()==source(p).encode());count_sources+=1
    # Mutation test independent of Python's optimisable assert mechanism.
    m=models['candidate_1'];cert=read(d/'safe_recovery_certificate.json');cert['mask']=1
    try:check(m.data(),cert,expected_hash=m.digest(),contract=m.contract,mask=7,truth=True)
    except ValueError:pass
    else:raise RuntimeError('tampered proof accepted')
    print(json.dumps({'status':'PASS','models':len(models),'audited_model_successors':edges,'preservation_bundles':len(pairs),'individual_proofs':len(individual),'inverse_proofs':len(inverse),'inverse_model_successors':inv_edges,'native_build_records':len(builds),'runtime_trace_rows':len(trace),'runtime_path_records':len(paths),'physical_fault_events_in_path_logs':faults,'reconstruction_events_in_path_logs':repairs,'source_pairs':count_sources,'tampered_proof':'REJECTED'},indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--dir',type=Path,default=ROOT/'results');a.add_argument('--registry',type=Path);z=a.parse_args();verify(z.dir,z.registry or z.dir/'trusted_registry.json')
