"""Frozen second-domain experiments and guarded actual PCEC activation."""
import csv,copy,hashlib,itertools,json,os,shutil,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
import model, native, boundary_pcec as bp, boundary_checker as bc
from benchmark import write_json,write_csv
from ledger_service import create,post,inspect
ROOT=Path(__file__).parent.resolve()
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def read_design():
    h,f=(ROOT/'DOMAIN_LOCK.txt').read_text().split();need(hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h,'domain design changed');return json.loads((ROOT/f).read_text())
def arch(v,d):return {'d':4,'rules':[[d['recipes'][i]['support'],1,1] for i in v['recipes']],'cap':v['cap'],'budget':d['contract']['budget'],'obs':v['obs']}
def pure(events):
    st={};hist=[];accepted=[]
    for sku,q in events:
        ok=st.get(sku,0)+q>=0;accepted.append(ok)
        if ok:st[sku]=st.get(sku,0)+q;hist.append([len(hist)+1,sku,q])
    return {'events':hist,'stock':st},accepted

def cli(db,variant,op,*args):
    return json.loads(subprocess.check_output([sys.executable,'-S',str(ROOT/'ledger_service.py'),op,str(db),variant,*map(str,args)],text=True,timeout=10))
def initialise(root,d,variant,execute_cli=False):
    p=root/'live.db';create(p);expected,flags=pure(d['events'])
    actual=[]
    for sku,q in d['events']:actual.append(post(p,sku,q,variant))
    need(actual==flags,'initial transactions')
    # Four independently encoded channels + optional shared checkpoint.
    snap=inspect(p,'aggregate');need(snap==expected,'fixture mismatch')
    write_json(root/'events.json',{'events':snap['events']});write_json(root/'checkpoint.json',snap);write_json(root/'shared.json',snap)
    with open(root/'audit.csv','w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['kind','seq','sku','delta','qty']);w.writerows([['event',i,s,q,''] for i,s,q in snap['events']]);w.writerows([['stock','',s,'',q] for s,q in sorted(snap['stock'].items())])
    with sqlite3.connect(p) as src,sqlite3.connect(root/'snapshot.db') as dest:src.backup(dest)
    return expected

def prepare(root,d,v,selected):
    a=arch(v,d);need(len(selected)==len(set(selected)) and all(type(i) is int and 0<=i<len(a['rules']) for i in selected),'invalid preparation');need(len(selected)<=a['cap'],'capacity');need(len(selected)<=min(a['budget']),'resource')
    p=root/'prepared';p.mkdir();manifest={}
    for i in selected:
        r=d['recipes'][v['recipes'][i]];name=f'r{i}.py';code=f'import sys\nsys.path.insert(0,{str(ROOT)!r})\nfrom ledger_service import restore\nrestore({r["id"]!r},sys.argv[1]+"/"+{r["source"]!r},sys.argv[2])\n'
        (p/name).write_bytes(code.encode());manifest[name]=hashlib.sha256(code.encode()).hexdigest()
    return manifest

def inject(root,d,fault):
    # Only known files inside fresh owned experiment directory.
    for f in ['live.db']+[r['source'] for r in d['recipes']]:
        if f not in d['fault_survivors'][fault]:(root/f).unlink()
    need(not (root/'live.db').exists(),'live database not deleted')

def trial(d,v,u,selected,fault,choose=None):
    a=arch(v,d);start=time.perf_counter_ns()
    with tempfile.TemporaryDirectory(prefix='cap5b-ledger-') as name:
        root=Path(name);expected=initialise(root,d,v['service']);manifest=prepare(root,d,v,selected);inject(root,d,fault)
        # Pre-shock plan is defined only by declared catalogue and public observation.
        # For deliberately failing control, choose first prepared module if none covers the group; no retry.
        obs=a['obs'][fault];block=sum(1<<j for j in range(4) if u>>j&1 and a['obs'][j]==obs)
        planned=[i for i in selected if a['rules'][i][0]&block==block]
        choice=choose if choose is not None else (planned[0] if planned else selected[0] if selected else None)
        actual=False;state_match=False;post_match=False;stderr='';rc=None
        if choice is not None:
            path=root/'prepared'/f'r{choice}.py';need(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==manifest[path.name],'prepared module changed')
            rr=subprocess.run([sys.executable,'-S',str(path),str(root),str(root/'live.db')],capture_output=True,text=True,timeout=10);rc=rr.returncode
            if rc==0:
                state_match=cli(root/'live.db',v['service'],'inspect')==expected
                acts=[cli(root/'live.db',v['service'],'post',sku,q) for sku,q in d['probe_events']]
                final,flags=pure(d['events']+d['probe_events']);post_match=acts==flags[len(d['events']):] and cli(root/'live.db',v['service'],'inspect')==final
                actual=state_match and post_match
            else:stderr=rr.stderr.splitlines()[-1] if rr.stderr else ''
        predicted=choice is not None and bool(a['rules'][choice][0]&(1<<fault));need(actual==predicted,'physical recovery mismatch')
        return {'variant':v['id'],'union':u,'selected':selected,'fault':fault,'observation':obs,'chosen':choice,'deleted_live':True,'restored':actual,'predicted':predicted,'state_match':state_match,'post_match':post_match,'returncode':rc,'error':stderr,'elapsed_ns':time.perf_counter_ns()-start}

def test_function(d,v):
    with tempfile.TemporaryDirectory(prefix='cap5b-functional-') as name:
        db=Path(name)/'service.db';cli(db,v['service'],'create');expected,flags=pure(d['events']+d['probe_events']);actual=[cli(db,v['service'],'post',sku,q) for sku,q in d['events']+d['probe_events']];state=cli(db,v['service'],'inspect');return actual==flags and state==expected

def oracle_physical(a,u,support):
    for k in range(a['cap']+1):
        for sel in itertools.combinations(range(len(a['rules'])),k):
            if k>min(a['budget']):continue
            groups={}
            for f in range(4):
                if u&(1<<f):groups.setdefault(a['obs'][f],set()).add(f)
            if all(any(all(support[i][f] for f in group) for i in sel) for group in groups.values()):return True,list(sel)
    return False,None

def activate_ledger(work,version,variant,contract,old,new,packet,allow_functional=False):
    """Versioned admission in trusted private workspace. Actual service tests precede activation."""
    work=Path(work);d=read_design();need(contract==d['contract'] and model.sha(contract)==model.sha(d['contract']),'unauthorised frozen recovery contract');need(test_function(d,variant),'functional contract failed')
    if (work/'CURRENT').exists():
        name=(work/'CURRENT').read_text().strip();need(Path(name).name==name,'invalid current');bound=json.loads((work/name/'version.json').read_text());need(bound['model']==old and bound['contract_sha']==model.sha(contract),'stale/wrong active version')
        need(hashlib.sha256((work/name/'version.json').read_bytes()).hexdigest()==(work/name/'version.sha').read_text().strip(),'active version digest mismatch')
    else:need(old==new,'bad bootstrap')
    need(arch(variant,d)==new,'new architecture mismatch')
    if not allow_functional:need(bc.check(old,new,contract,packet)=='PRESERVED','boundary loss or unknown')
    need(type(version) is str and version not in ('','.','..') and Path(version).name==version,'invalid version name');dest=work/version;dest.mkdir();write_json(dest/'version.json',{'variant':variant,'model':new,'contract_sha':model.sha(contract)});(dest/'version.sha').write_text(hashlib.sha256((dest/'version.json').read_bytes()).hexdigest()+'\n');(work/'CURRENT.tmp').write_text(version+'\n');os.replace(work/'CURRENT.tmp',work/'CURRENT')

def active_trial(work,d,u,selected,fault):
    work=Path(work);name=(work/'CURRENT').read_text().strip();need(Path(name).name==name,'invalid active path');p=work/name/'version.json';need(hashlib.sha256(p.read_bytes()).hexdigest()==(work/name/'version.sha').read_text().strip(),'active binding mismatch');bound=json.loads(p.read_text());need(bound['model']==arch(bound['variant'],d) and bound['contract_sha']==model.sha(d['contract']),'active model mismatch');return trial(d,bound['variant'],u,selected,fault)

def main(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);d=read_design();vs=d['variants'];contract=d['contract'];base=arch(vs[0],d);supports=[];physical=[];functions=[];comparisons=[];families=[];packets={};admissions=[]
    # Test all five actual recipes in each of four physical failure states (not assumed from descriptor).
    sup_variant={'id':'all_recipes','service':'materialized','cap':4,'obs':[0,1,2,3],'recipes':list(range(5))}
    for i in range(5):
        row=[]
        for f in range(4):
            t=trial(d,sup_variant,1<<f,[i],f,choose=i);supports.append(t);row.append(t['restored'])
        physical.append(row)
    for v in vs:
        ok=test_function(d,v);functions.append({'variant':v['id'],'pass':ok});need(ok==(v['id']!='invalid_service'),'functional expectation')
        a=arch(v,d);fs=[];support=[physical[i] for i in v['recipes']];witness={}
        for u in range(16):
            truth,sel=oracle_physical(a,u,support);dp,p=bp.exact(a,u);need(dp==truth,'physical support oracle discrepancy');need(bc.verify(a,u,p)==truth,'proof mismatch');fs.append(truth);witness[u]=sel;families.append({'variant':v['id'],'u':u,'feasible':truth,'witness':sel})
        packet=bp.make_packet(base,a,contract);status=bc.check(base,a,contract,packet);packets[v['id']]=packet
        # All maximal feasible sets in each valid variant. Negative variant intentionally rejected; no recovery trials.
        if ok:
            for u in model.maximal(fs):
                for f in range(4):
                    if u>>f&1:comparisons.append({'group':'maximal',**trial(d,v,u,witness[u],f)})
        with tempfile.TemporaryDirectory(prefix='cap5b-admit-') as name:
            work=Path(name);activate_ledger(work,'base',vs[0],contract,base,base,bp.make_packet(base,base,contract));accepted=True;err=''
            try:activate_ledger(work,'candidate',v,contract,base,a,packet)
            except (RuntimeError,ValueError) as e:accepted=False;err=str(e)
            need(accepted==(ok and status=='PRESERVED'),'bad admission');need((work/'CURRENT').read_text().strip()==('candidate' if accepted else 'base'),'incorrect active version')
            admissions.append({'variant':v['id'],'functional':ok,'preservation':status,'accepted':accepted,'error':err,'families':sum(fs),'individuals':sum(fs[1<<i] for i in range(4))})
            if accepted and status=='PRESERVED':
                full=15;sel=witness[full]
                if sel is not None:
                    for f in range(4):comparisons.append({'group':'active_positive',**active_trial(work,d,full,sel,f)})
            if ok and status=='LOSS':
                # Explicit negative control: conventional functional-only admission.
                activate_ledger(work,'negative_control',v,contract,base,a,packet,allow_functional=True)
                # Largest old obligation is all 4; select a max feasible subset (or empty) prior to shock.
                candidates=model.maximal(fs);u0=max(candidates,key=lambda u:(u.bit_count(),-u)) if candidates else 0;sel=witness[u0]
                for f in range(4):comparisons.append({'group':'negative_control',**active_trial(work,d,15,sel,f)})
    # Concrete gate results. No deletion outside fresh fixture.
    write_json(out/'supports.json',supports);write_json(out/'families.json',families);write_json(out/'packets.json',packets);write_csv(out/'admissions.csv',admissions);write_json(out/'physical_trials.json',comparisons);write_json(out/'functional.json',functions)
    summary={'support_trials':len(supports),'support_success':sum(x['restored'] for x in supports),'family_checks':len(families),'functional_checks':len(functions),'admissions':admissions,'maximal_trials':sum(x['group']=='maximal' for x in comparisons),'maximal_success':sum(x['group']=='maximal' and x['restored'] for x in comparisons),'negative_trials':sum(x['group']=='negative_control' for x in comparisons),'negative_success':sum(x['group']=='negative_control' and x['restored'] for x in comparisons),'active_positive_trials':sum(x['group']=='active_positive' for x in comparisons),'active_positive_success':sum(x['group']=='active_positive' and x['restored'] for x in comparisons),'physical_total':len(supports)+len(comparisons)};write_json(out/'summary.json',summary);print(json.dumps(summary,indent=2))
if __name__=='__main__':main(sys.argv[1])
