"""CAP-Lab: native execution, abstract certificates and replay."""
import csv,json,os,platform,random,tempfile,time
from pathlib import Path
from dataclasses import asdict,replace
from dsl import *
from native import Native,toolchain,source
from runtime import Lab
from rewrite import candidate,proxy
from conformance import audit_representatives
from upstream import load,ROOT
UPSTREAM_COUNT=load()
from insurance3b import Spec,compile as compile_game,audit_model,emergency_law
from game import DecisionEngine,antichain,member
from theory_tools import bundle
from checker3b import check,check_preservation
RESULTS=ROOT/'results';SEED=20261130

def eq(a,b,msg):need(a==b,f'{msg}: {a!r} != {b!r}')
def spec_for(p,**kwargs):
    m=rule_mask(p['R']);base=dict(n=2,envelopes=(1,2,3),rounds=1,capacity=rule_capacity(p['R']),energy=2,audit=0,emergency=0,revocations=0,horizon=3,sensor='full',diagnose=False,initial_rules=m,initial_certs=m);base.update(kwargs);return Spec(**base)
def model(lab):
    for k in NAMES:
        v=lab.native.check(lab.active,k)
        if k!='R':eq(v,FUNCTIONAL[k],f'{k} contract')
    sp=replace(lab.sp,initial_rules=lab.rules(),initial_certs=lab.certs());eq(sp,lab.sp,'native derived spec')
    M,S=compile_game(sp);return M,S,audit_model(sp,M,S)
def save_case(name,lab,M,S,E):
    write_json(RESULTS/(name+'.json'),{'spec':asdict(lab.sp),'programs':{k:lab.recipe(k) for k in NAMES},'version_sha256':lab.version,'contract_sha256':CONTRACT_SHA,'model_sha256':M.digest(),'model':M.data(),'states':S,'audited_successors':E,
      'initial_native_bindings':{k:read_json(lab.active/(k+'.binding.json')) for k in NAMES},
      'initial_certificates':{str(i):read_json(lab.cert_path(i)) for i in range(lab.sp.n) if lab.cert_path(i).is_file()}})
def save_bundle(name,before,after,bun):
    check_preservation(before.data(),after.data(),bun,before_hash=before.digest(),after_hash=after.digest(),contract=before.contract,expected=bun['preserves']);write_json(RESULTS/(name+'.json'),bun)
def summary(M):
    ac=antichain(M);return {'maximal_masks':list(ac),'families':sum(member(m,ac) for m in range(1<<len(M.labels))), 'marginal':sum(member(1<<i,ac) for i in range(len(M.labels)))}
class Replay:
    def __init__(self,root,native):self.root=root;self.native=native;self.counter=0;self.trace=[];self.paths=[];self.transitions=0;self.nodes=0
    def new(self):self.counter+=1;return self.root/f'lab_{self.counter}'
    def policy(self,programs,sp,M,states,mask,cert,tag):
        need(cert['yes']);check(M.data(),cert,expected_hash=M.digest(),contract=M.contract,mask=mask,truth=True)
        st={s:i for i,s in enumerate(states)};start=len(self.paths);nodes0=self.nodes;trans0=self.transitions
        def walk(lab,ref,h):
            self.nodes+=1;p=cert['nodes'][ref];sid=st[lab.snapshot()];obs=lab.observation();eq(obs,M.obs[sid],'runtime observation');eq(lab.terminal(),M.goal[sid],'runtime goal');j=sp.envelopes.index(lab.env)
            need([j,sid] in [list(x) for x in p['belief']] and p['h']==h,'policy belief mismatch')
            if h==0:
                need(lab.terminal());eq(lab.native.check(lab.active,'P'),FUNCTIONAL['P'],'terminal service contract');self.paths.append({'tag':tag,'envelope':lab.env,'terminal':list(lab.snapshot()),'events':lab.log});return
            a=M.actions[p['action']];choices=lab.choices(a);expected=set(M.trans[sid][p['action']]);actual=set();nxt=[]
            for choice in choices:
                child=lab.clone(self.new()) if len(choices)>1 else lab
                child.action(a,choice);ns=st[child.snapshot()];actual.add(ns);self.transitions+=1;ob=child.observation();eq(ob,M.obs[ns],'successor observation');eq(child.terminal(),M.goal[ns],'successor goal');need(ob in p['branches'],'unexpected observation')
                self.trace.append({'tag':tag,'label':j,'from':sid,'action':a,'choice':choice,'to':ns,'observation':ob});nxt.append((child,p['branches'][ob]))
            eq(actual,expected,'all successors for chosen action')
            for child,sub in nxt:walk(child,sub,h-1)
        for j,env in enumerate(sp.envelopes):
            if not (mask>>j&1):continue
            lab=Lab(self.new(),programs,sp,self.native,env);sid=st[lab.snapshot()];need(sid in M.initial[j]);walk(lab,cert['root'][lab.observation()],M.horizon)
        return {'paths':len(self.paths)-start,'nodes':self.nodes-nodes0,'transitions':self.transitions-trans0}
    def manual(self,programs,sp,M,states,env,actions,tag):
        lab=Lab(self.new(),programs,sp,self.native,env);st={s:i for i,s in enumerate(states)}
        for a,c in actions:
            sid=st[lab.snapshot()];lab.action(a,c);ns=st[lab.snapshot()];need(ns in M.trans[sid][M.actions.index(a)],'manual successor mismatch');eq(lab.observation(),M.obs[ns],'manual observation');eq(lab.terminal(),M.goal[ns],'manual goal');self.transitions+=1;self.trace.append({'tag':tag,'from':sid,'action':a,'choice':c,'to':ns,'observation':lab.observation()})
        self.paths.append({'tag':tag,'envelope':env,'terminal':lab.snapshot(),'failed':lab.failed,'events':lab.log});return lab

def timed_pair(name,sp0,sp1,reps=7):
    rows=[]
    for rep in range(reps):
        for method in (('cold','incremental') if rep%2==0 else ('incremental','cold')):
            t0=time.perf_counter_ns();old,os=compile_game(sp0);audit_model(sp0,old,os);eng=DecisionEngine(old)
            for m in range(1<<len(old.labels)):
                c=eng.decide(m);check(old.data(),c,expected_hash=old.digest(),contract=old.contract,mask=m,truth=c['yes'])
            t1=time.perf_counter_ns();new,ns=compile_game(sp1);audit_model(sp1,new,ns)
            if method=='incremental':eng.update(new)
            else:eng=DecisionEngine(new)
            truths=[]
            for m in range(1<<len(new.labels)):
                c=eng.decide(m);check(new.data(),c,expected_hash=new.digest(),contract=new.contract,mask=m,truth=c['yes']);truths.append(c['yes'])
            t2=time.perf_counter_ns();rows.append({'pair':name,'rep':rep,'method':method,'old_setup_ns':t1-t0,'new_phase_ns':t2-t1,'total_ns':t2-t0,'expanded':eng.stats['expanded'],'hits':eng.stats['hits'],'invalidated':eng.stats['invalidated'],'changed_facts':eng.stats['changed_facts'],'truths':''.join('1' if t else '0' for t in truths)})
    need(len({r['truths'] for r in rows})==1,'timed methods disagree');return rows

def tests(out=RESULTS,measure=True):
    global RESULTS;RESULTS=out;out.mkdir(parents=True,exist_ok=True)
    native=Native();compiler=toolchain();result={'upstream_manifest_entries':UPSTREAM_COUNT,'compiler':compiler,'python':platform.python_version(),'platform':platform.system()+' '+platform.machine(),'seed':SEED,'contract_sha256':CONTRACT_SHA};write_json(out/'contract.json',CONTRACT)
    with tempfile.TemporaryDirectory(prefix='cap4a-') as td:
        root=Path(td);replay=Replay(root,native);p=original();base=Lab(replay.new(),p,spec_for(p),native,3);M0,S0,E0=model(base);save_case('base',base,M0,S0,E0);result['base']=summary(M0)
        candrows=[];versions={}
        for command in (0,1,2):
            pp,op=candidate(p,command,native,base.active);lab=Lab(replay.new(),pp,spec_for(pp),native,3);M,S,E=model(lab);bn=bundle(M0,M);save_case(f'candidate_{command}',lab,M,S,E);save_bundle(f'candidate_{command}_proof',M0,M,bn)
            a={**op,'proxy':proxy(pp),'dsl_bytes':sum(len(canonical(v)) for v in pp.values()),'c_source_bytes':sum((lab.active/(k+'.c')).stat().st_size for k in NAMES),'binary_bytes':sum((lab.active/(k+'.exe')).stat().st_size for k in NAMES),'functional_pass':True,'preserves':bn['preserves'],**summary(M)}
            if not bn['preserves']:a['minimal_loss_mask']=bn['loss']
            candrows.append(a);versions[command]=(pp,lab,M,S)
        greedy=min(candrows,key=lambda r:(r['proxy'],r['command']));epca=min((r for r in candrows if r['preserves']),key=lambda r:(r['proxy'],r['command']));need(greedy['command']==2 and epca['command']==1,'unexpected selection');result['regression']={'candidates':candrows,'functional_only_accepts':len(candrows),'greedy':greedy,'epca':epca}
        badp,badlab,badM,badS=versions[2];goodp,goodlab,goodM,goodS=versions[1]
        res=replay.manual(badp,badlab.sp,badM,badS,2,[('shock',(1,False)),('repair_g:1',None)],'greedy_failure');need(res.failed and res.av()==0)
        pos=DecisionEngine(goodM).decide(goodM.universe);write_json(out/'safe_recovery_certificate.json',pos);result['who_repairs_repairer']=replay.policy(goodp,goodlab.sp,goodM,goodS,goodM.universe,pos,'safe_recovery')
        # Higher-order loss: capacity is encoded in R(2) and enforced at run time.
        hp={**p,'R':rule_program(0,2)};hsp=spec_for(hp,envelopes=(1,2),energy=4,audit=1,horizon=6)
        hl=Lab(replay.new(),hp,hsp,native,1);hm,hs,he=model(hl);save_case('joint_before',hl,hm,hs,he)
        hpp,hop=candidate(hp,7,native,hl.active);hsp1=spec_for(hpp,envelopes=(1,2),energy=4,audit=1,horizon=6)
        hl1=Lab(replay.new(),hpp,hsp1,native,1);hm1,hs1,he1=model(hl1);save_case('joint_after',hl1,hm1,hs1,he1);hb=bundle(hm,hm1);need(not hb['preserves'] and hb['loss']==3);save_bundle('joint_loss_proof',hm,hm1,hb)
        joint={'change':hop,'before':summary(hm),'after':summary(hm1),'minimal_loss_mask':hb['loss']}
        hc=DecisionEngine(hm).decide(3);write_json(out/'joint_before_recovery_proof.json',hc);joint['replay_before']=replay.policy(hp,hsp,hm,hs,3,hc,'joint_before')
        joint['replay_after_singletons']=[]
        for mask in (1,2):
            hc=DecisionEngine(hm1).decide(mask);write_json(out/f'joint_after_singleton_{mask}_proof.json',hc);joint['replay_after_singletons'].append(replay.policy(hpp,hsp1,hm1,hs1,mask,hc,f'joint_after_{mask}'))
        rr=replay.manual(hpp,hsp1,hm1,hs1,1,[('add:0',None),('add:1',None)],'joint_capacity_rejection');need(rr.failed and rr.rules()==1)
        result['higher_order_loss']=joint
        ship=root/'ship';ship.mkdir();cur=ship/'CURRENT';current=p;history=[];old=M0
        def install(ptr):
            tmp=ship/'CURRENT.tmp';tmp.write_text(ptr,encoding='utf-8');os.replace(tmp,cur)
        oldlab=base;install(str(base.root))
        for command in (1,3,4,5):
            actual=Path(cur.read_text());eq(actual,oldlab.root,'current version pointer');pp,op=candidate(current,command,native,actual/'active');need(len(op['changes'])==1,'expected single component rewrite')
            lab=Lab(replay.new(),pp,spec_for(pp),native,3);new,S,E=model(lab);bn=bundle(old,new);need(bn['preserves']);save_case(f'ship_{command}',lab,new,S,E);save_bundle(f'ship_{command}_proof',old,new,bn);install(str(lab.root));history.append({**op,'before':{k:digest(v) for k,v in current.items()},'after':lab.version.copy(),'native_contracts':True,'preserves':True,'rule_certs_reissued':lab.certs().bit_count()});current=pp;old=new;oldlab=lab
        need(all(digest(p[k])!=digest(current[k]) for k in NAMES));finalcert=DecisionEngine(old).decide(old.universe);write_json(out/'ship_final_recovery_proof.json',finalcert);result['ship']={'versions':history,'components_replaced':4,'final_model':summary(old),'recovery':replay.policy(current,oldlab.sp,old,S,old.universe,finalcert,'ship_final')}
        for name,pp in [('original',p),('safe',goodp),('greedy',badp),('ship_final',current)]:
            d=out/'sources'/name;d.mkdir(parents=True,exist_ok=True)
            for k,v in pp.items():write_json(d/(k+'.json'),v);(d/(k+'.c')).write_bytes(source(v).encode('utf-8'))
        extinction={}
        for a in (0,1):
            sp=spec_for(p,rounds=2,energy=4,audit=a,revocations=1,horizon=7);lab=Lab(replay.new(),p,sp,native,3);M,S,E=model(lab);save_case(f'evidence_{a}',lab,M,S,E);c=DecisionEngine(M).decide(M.universe);check(M.data(),c,expected_hash=M.digest(),contract=M.contract,mask=M.universe,truth=c['yes']);write_json(out/f'evidence_{a}_proof.json',c);ex=summary(M)
            if a:need(c['yes']);ex['replay']=replay.policy(p,sp,M,S,M.universe,c,'evidence_restored')
            else:
                need(not c['yes']);r=replay.manual(p,sp,M,S,1,[('shock',(0,True)),('repair_g:0',None)],'evidence_extinction');need(r.failed and r.rules()==3 and r.certs()==2)
            extinction[str(a)]=ex
        result['evidence_extinction']=extinction
        inv=[];inv_proofs=[]
        for cap in range(3):
            for mask in range(4):
                if mask.bit_count()>cap:continue
                for emergency in range(3):
                    for audit in range(2):
                        pp={**p,'R':rule_program(mask,cap)};sp=spec_for(pp,capacity=cap,energy=3,audit=audit,emergency=emergency,horizon=5);M,S=compile_game(sp);audit_model(sp,M,S);c=DecisionEngine(M).decide(M.universe);check(M.data(),c,expected_hash=M.digest(),contract=M.contract,mask=M.universe,truth=c['yes']);eq(c['yes'],emergency_law(sp,M.universe),'T16 inverse oracle');inv.append({'capacity':cap,'initial_rules':mask,'emergency':emergency,'audit':audit,'cost':3*cap+mask.bit_count()+emergency+2*audit,'feasible':c['yes']});inv_proofs.append({'spec':asdict(sp),'model_sha256':M.digest(),'proof':c})
        best=min((r for r in inv if r['feasible']),key=lambda r:(r['cost'],r['capacity'],r['initial_rules'],r['emergency'],r['audit']));need(best['cost']==6)
        pp={**p,'R':rule_program(best['initial_rules'],best['capacity'])};sp=spec_for(pp,capacity=best['capacity'],energy=3,audit=best['audit'],emergency=best['emergency'],horizon=5);lab=Lab(replay.new(),pp,sp,native,3);M,S,E=model(lab);save_case('minimum_insurance',lab,M,S,E);cert=DecisionEngine(M).decide(M.universe);write_json(out/'minimum_insurance_proof.json',cert);result['minimum_insurance']={'designs':len(inv),'feasible':sum(r['feasible'] for r in inv),'best':best,'replay':replay.policy(pp,sp,M,S,M.universe,cert,'minimum_insurance'),'weights':{'capacity':3,'initial_rule':1,'emergency':1,'audit':2}}
        hidden=spec_for(p,energy=3,audit=1,horizon=4,sensor='hidden',diagnose=True,diag_energy=1,diag_audit=1);lab=Lab(replay.new(),p,hidden,native,3);M,S,E=model(lab);save_case('hidden_diagnosis',lab,M,S,E);c=DecisionEngine(M).decide(M.universe);need(c['yes']);write_json(out/'hidden_diagnosis_proof.json',c);result['hidden_diagnosis']=replay.policy(p,hidden,M,S,M.universe,c,'hidden_diagnosis')
        reject=[]
        def expect(name,fn):
            try:fn()
            except (ValueError,TypeError,KeyError):reject.append(name)
            else:raise RuntimeError('negative test accepted: '+name)
        expect('unknown_instruction',lambda:make('P',[['exec',0]]));expect('invalid_type',lambda:make('M',[['add',1]]));expect('out_of_domain_literal',lambda:make('P',[['xor',16]]));expect('functional_regression',lambda:check_programs({**p,'P':make('P',[['xor',0]])},2))
        t=Lab(replay.new(),p,spec_for(p),native,1);(t.active/'P.exe').write_bytes(b'altered');expect('native_binary_integrity',lambda:native.run(t.active,'P',0))
        t=Lab(replay.new(),p,spec_for(p),native,1);t.action('shock',(0,False));write_json(t.recipes/(t.version['G']+'.json'),make('G',[['and',0]]));expect('recipe_integrity',lambda:t.action('repair_g:0'))
        t=Lab(replay.new(),p,spec_for(p),native,1);t.action('shock',(0,False));write_json(t.cert_path(0),{'payload':{},'sha256':'bad'});t.action('repair_g:0');need(t.failed);reject.append('invalid_certificate_blocks_repair');result['negative_tests']=reject
        t=Lab(replay.new(),p,spec_for(p),native,1);(t.active/'P.exe').write_bytes(b'altered');mb=read_json(t.active/'P.binding.json');mb['binary_sha256']=file_hash(t.active/'P.exe');write_json(t.active/'P.binding.json',mb);expect('self_consistent_unregistered_binary',lambda:native.run(t.active,'P',0))
        rnd=random.Random(SEED);fuzz=root/'fuzz';fuzz.mkdir()
        for i in range(40):
            code=[]
            for _ in range(rnd.randint(1,8)):
                op=rnd.choice(('add','xor','and','rol','lut'));a=[rnd.randrange(16) for _ in range(16)] if op=='lut' else rnd.randrange(4 if op=='rol' else 16);code.append([op,a])
            native.build(make('P',code),fuzz)
        result['fuzz_programs']=40;result['conformance']=audit_representatives(base,M0,S0,root/'representatives');result['native_stats']=native.stats.copy();result['replay']={'paths':len(replay.paths),'nodes':replay.nodes,'transitions':replay.transitions,'positive_paths':sum('failed' not in x for x in replay.paths),'manual_negative_paths':sum(x.get('failed',False) for x in replay.paths)};write_json(out/'runtime_trace.json',replay.trace);write_json(out/'runtime_paths.json',replay.paths);write_json(out/'native_builds.json',native.builds)
    write_json(out/'inverse_certificates.json',inv_proofs)
    with (out/'inverse_design.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(inv[0]));w.writeheader();w.writerows(inv)
    with (out/'candidates.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=['command','native_opcode','changes','proxy','dsl_bytes','c_source_bytes','binary_bytes','functional_pass','preserves','maximal_masks','families','marginal','minimal_loss_mask']);w.writeheader();w.writerows(candrows)
    registry={}
    for f in sorted(out.glob('*.json')):
        with f.open(encoding='utf-8') as fp:z=json.load(fp)
        if isinstance(z,dict) and {'model','programs','spec'}<=set(z):registry[f.stem]={'record_sha256':file_hash(f),'model_sha256':z['model_sha256'],'contract_sha256':CONTRACT_SHA}
    write_json(out/'trusted_registry.json',registry)
    write_json(out/'results.json',result)
    if measure:
        rows=timed_pair('equivalent_native_rewrite',spec_for(p),spec_for(goodp))+timed_pair('pruned_repair_rule',spec_for(p),spec_for(badp))
        with (out/'timing.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(json.dumps(result,indent=2));return result
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=RESULTS);ap.add_argument('--no-timing',action='store_true');args=ap.parse_args();tests(args.out,not args.no_timing)
