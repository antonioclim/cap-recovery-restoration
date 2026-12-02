"""7D controlled implementation-to-model experiments. Fresh output directory only."""
import argparse,csv,hashlib,itertools,json,shutil,sqlite3,subprocess,sys,tempfile
from pathlib import Path
from collections import defaultdict
import producer,checker
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'code/historical'))
import native,ledger_service as ledger

def require(ok,msg):
 if not ok: raise RuntimeError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def bits(x):return [f for f in range(x.bit_length()) if x>>f&1]
def pure_step(s,op,x):
 if op=='step':s=(s+x)%32
 elif op=='reset':s=0
 elif op!='peek':raise ValueError(op)
 return s,s^5

def native_run(exe,cmd):
 r=subprocess.run([str(exe.resolve())],input=''.join(f'{a} {b}\n' for a,b in cmd),text=True,capture_output=True,check=True,timeout=10)
 return [tuple(map(int,l.split())) for l in r.stdout.splitlines()]
def expected_steps(s,cmd):
 out=[]
 for op,x in cmd:s,y=pure_step(s,op,x);out.append((s,y))
 return out
INIT=[('step',7),('step',3),('peek',0)]
CONT=[('peek',0),('step',2),('step',31),('reset',0),('step',17)]

def prepare_c_templates(out):
 cdir=out/'compiled_sources';cdir.mkdir();n=0;res={}
 for version,fn in [('old','dsl_old.json'),('updated','dsl_updated.json')]:
  p=read(ROOT/'fixtures'/fn);require(p['width']==5,'width changed');path=cdir/f'{version}.c';path.write_text(native.c_source(p));exe=cdir/f'{version}.exe'
  subprocess.run(['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror',str(path),'-o',str(exe)],check=True,capture_output=True,timeout=10)
  cmds=[];truth=[]
  for s,x,op in itertools.product(range(32),range(32),['step','peek','reset']):cmds.extend([('restore',s),(op,x)]);truth.append(pure_step(s,op,x))
  require(native_run(exe,cmds)==truth,'functional contract mismatch');n+=len(truth);res[version]=(path,exe)
 return res,n

def pure_ledger(events):
 hist=[];stock={};flags=[]
 for sku,delta in events:
  x=stock.get(sku,0)+delta;ok=x>=0;flags.append(ok)
  if ok:stock[sku]=x;hist.append([len(hist)+1,sku,delta])
 return dict(events=hist,stock=stock),flags
LEDGER_DESIGN=read(ROOT/'fixtures/ledger_5B.json')

def initialise(root,case,version,templates,selected,ids):
 ready=root/'ready';ready.mkdir();domain=case['domain']
 if domain=='C11':
  src,exe=templates[version];shutil.copyfile(src,root/'live.c');shutil.copy2(exe,root/'live.exe');initial=native_run(root/'live.exe',INIT);require(initial==expected_steps(0,INIT),'initial C state');state=initial[-1][0];dump(root/'state.json',{'state':state})
  for j in selected:
   p=ready/ids[j];p.mkdir();shutil.copyfile(root/'live.c',p/'source.c');shutil.copyfile(root/'state.json',p/'checkpoint.json')
  return dict(state=state,source_sha=sha(src))
 if domain=='SQLite':
  p=root/'live.db';ledger.create(p);events=LEDGER_DESIGN['events'];expected,flags=pure_ledger(events);service='aggregate' if version=='old' else 'materialized'
  require([ledger.post(p,s,q,service) for s,q in events]==flags,'initial ledger acceptance');require(ledger.inspect(p,'materialized')==expected,'initial ledger state')
  for j in selected:
   r=case['recipes'][ids[j]];dest=ready/ids[j];dest.mkdir();dst=dest/r['source'];kind=r['kind']
   if kind=='event_json':dump(dst,{'events':expected['events']})
   elif kind in ('checkpoint_json','shared_checkpoint'):dump(dst,expected)
   elif kind=='audit_csv':
    with dst.open('w',newline='',encoding='utf-8') as f:
     w=csv.writer(f);w.writerow(['kind','seq','sku','delta','qty']);w.writerows([['event',i,s,q,''] for i,s,q in expected['events']]);w.writerows([['stock','',s,'',q] for s,q in sorted(expected['stock'].items())])
   elif kind=='sqlite_snapshot':
    with sqlite3.connect(p) as source,sqlite3.connect(dst) as target:source.backup(target)
   else:raise ValueError(kind)
  return expected
 for j in selected:
  dest=ready/ids[j];dest.mkdir();dump(dest/'route.json',case['recipes'][ids[j]]['path'])
 return None

def independent_model(case,mask,old=False):
 i=case['instance'];m=i['old' if old else 'base'];ids=list(case['old_ids' if old else 'base_ids']);labels=[(x,) for x in m['obs']];cap=m['cap'];bud=m['budgets'][:]
 if not old:
  for j in bits(mask):
   e=i['edits'][j];t=e['type'];v=e['value']
   if t=='rule':ids.append(case['implementation'][j])
   elif t=='slot':cap+=v
   elif t=='probe':labels=[x+(v[f],) for f,x in enumerate(labels)]
   elif t=='budget':bud=[x+y for x,y in zip(bud,v)]
   else:raise ValueError(t)
 require(len(ids)==len(set(ids)),'duplicate concrete recipe ID');return ids,labels,cap,bud

def prep_valid(case,arch,selected):
 ids,labels,cap,bud=arch
 return len(selected)==len(set(selected)) and all(type(j) is int and 0<=j<len(ids) for j in selected) and len(selected)<=cap and all(sum(case['recipes'][ids[j]]['resources'][r] for j in selected)<=v for r,v in enumerate(bud))

def policy_for(u,arch,supports,selected):
 ids,labels,cap,bud=arch;groups=defaultdict(list)
 for f in bits(u):groups[labels[f]].append(f)
 policy={};score=0
 for obs,fs in sorted(groups.items()):
  if not selected:policy[obs]=None;continue
  j=max(selected,key=lambda j:(sum(f in supports[ids[j]] for f in fs),-j));policy[obs]=j;score+=sum(f in supports[ids[j]] for f in fs)
 return policy,score

def best_preparation(case,u,arch,supports):
 ids,_,cap,_=arch;best=(-1,());pbest={}
 for n in range(min(cap,len(ids))+1):
  for sel in itertools.combinations(range(len(ids)),n):
   if not prep_valid(case,arch,sel):continue
   pol,score=policy_for(u,arch,supports,sel)
   if score>best[0]:best=(score,sel);pbest=pol
 return list(best[1]),pbest,best[0]

def physical_trial(case,version,arch,selected,policy,f,templates):
 ids,labels,_,_=arch;require(prep_valid(case,arch,selected),'invalid preparation before shock')
 with tempfile.TemporaryDirectory(prefix='cap7d-') as name:
  root=Path(name);expected=initialise(root,case,version,templates,selected,ids);domain=case['domain'];deleted=[]
  if domain!='Routing simulator':
   for p in (['live.c','live.exe','state.json'] if domain=='C11' else ['live.db']):(root/p).unlink();deleted.append(p)
   for j in selected:
    r=ids[j]
    if f not in case['recipes'][r]['survives']:shutil.rmtree(root/'ready'/r);deleted.append('ready/'+r)
  else:
   edges={tuple(edge) for r in case['recipes'].values() for edge in zip(r['path'],r['path'][1:])}
   for edge in case['extra']['removed_edges'][f]:edges.remove(tuple(edge));deleted.append('edge:'+':'.join(edge))
   dump(root/'graph.json',sorted(edges))
  dump(root/'observation.json',list(labels[f]));observed=tuple(read(root/'observation.json'));chosen=policy[observed];rc=None;success=False;source_match=False;state_match=False;continuation=False
  if chosen is not None:
   require(chosen in selected,'unprepared action');r=ids[chosen];path=root/'ready'/r
   if domain=='Routing simulator':
    route=read(path/'route.json');edges={tuple(e) for e in read(root/'graph.json')};success=all(edge in edges for edge in zip(route,route[1:]));state_match=success;continuation=success;rc=0 if success else 10
   else:
    proc=subprocess.run([sys.executable,'-S','-B',str(ROOT/'code/recover_worker.py'),domain,case['recipes'][r]['kind'],str(path),str(root)],capture_output=True,text=True,timeout=15);rc=proc.returncode
    if rc not in (0,10):raise RuntimeError('worker failure: '+str(rc)+' '+proc.stderr[-1000:])
    if rc==0 and domain=='C11':
     source_match=sha(root/'live.c')==expected['source_sha'];state=read(root/'state.json')['state'];state_match=state==expected['state'];continuation=native_run(root/'live.exe',[('restore',state),*CONT])==expected_steps(expected['state'],CONT);success=source_match and state_match and continuation
    elif rc==0:
     service='aggregate' if version=='old' else 'materialized';state_match=ledger.inspect(root/'live.db','materialized')==expected;probes=LEDGER_DESIGN['probe_events'];events=LEDGER_DESIGN['events'];final,flags=pure_ledger(events+probes)
     actual=[ledger.post(root/'live.db',s,q,service) for s,q in probes];continuation=actual==flags[len(events):] and ledger.inspect(root/'live.db','materialized')==final;success=state_match and continuation
  return dict(fault=f,observation=list(observed),chosen=None if chosen is None else ids[chosen],success=success,source_match=source_match if domain=='C11' else None,state_match=state_match,continuation=continuation,returncode=rc,deleted=deleted)

def calibration(case,templates):
 i=case['instance'];d=i['old']['d'];rows=[];measure={}
 for version,ids in [('old',case['old_ids']),('updated',list(dict.fromkeys(case['base_ids']+[v for v in case['implementation'] if v is not None])))]:
  supports={}
  for r in ids:
   supports[r]=[];arch=([r],[(0,)]*d,1,case['recipes'][r]['resources'])
   for f in range(d):
    row=physical_trial(case,version,arch,[0],{(0,):0},f,templates);row.update(case=case['name'],version=version,recipe=r,expected=f in case['recipes'][r]['survives']);rows.append(row)
    if row['success']:supports[r].append(f)
   require(supports[r]==case['recipes'][r]['survives'],'physical support differs '+case['name']+' '+r)
  measure[version]=supports
 return rows,measure

def compare_model(case,arch,mask,old,support):
 ids,labels,cap,bud=arch;model=case['instance']['old'] if old else producer.patched(case['instance'],mask)
 require(all((labels[a]==labels[b])==(model['obs'][a]==model['obs'][b]) for a in range(len(labels)) for b in range(len(labels))),'partition mismatch')
 require(cap==model['cap'] and bud==model['budgets'],'resource mismatch')
 require([[sum(1<<f for f in support[r]),*case['recipes'][r]['resources']] for r in ids]==model['rules'],'rule-index/support binding')

def main(out):
 out=Path(out);out.mkdir(parents=True,exist_ok=False);frozen=ROOT/'fixtures/design.json';require(sha(frozen)==(ROOT/'fixtures/DESIGN_SHA256.txt').read_text().strip(),'design digest');cases=read(frozen)
 templates,n=prepare_c_templates(out);all_cal=[];all_trials=[];summary=[];proofs={};models=[]
 for case in cases:
  name=case['name'];i=case['instance'];cal,support=calibration(case,templates);all_cal+=cal
  cert,metrics=producer.produce(i,shrink=False);verdict=checker.outcome(i,cert);require(verdict['status']=='VERIFIED_OPTIMAL','certificate verdict');proofs[name]=dict(instance=i,certificate=cert,verification=verdict,metrics=metrics)
  P=[v[0] for v in cert['old']['positive']];old_w={v[0]:v[1] for v in cert['old']['positive']};new_w=dict(cert['positive'])
  variants=[('old',0,True),('base',0,False),*((v,m,False) for v,m in case['controls'].items()),('certified',cert['mask'],False)]
  for variant,mask,old in variants:
   arch=independent_model(case,mask,old);version='old' if old else 'updated';s=support[version];compare_model(case,arch,mask,old,s)
   abstract=producer.Solver(i['old'] if old else producer.patched(i,mask),producer.Meter(20_000_000));n_full=0;count=0;success=0;policy_records=[]
   for u in P:
    best,bpol,bscore=best_preparation(case,u,arch,s);feasible=bscore==u.bit_count();require(feasible==(abstract.solve(u) is not None),'independent feasibility disagreement');n_full+=feasible
    sel=old_w[u] if old else new_w[u] if variant=='certified' else best
    require(prep_valid(case,arch,sel),'concrete preparation');pol,score=policy_for(u,arch,s,sel);require(score==bscore,'selected prep not optimal');policy_records.append(dict(union=u,prepared=sel,policy=[[list(k),v] for k,v in sorted(pol.items())],guaranteed=feasible))
    for f in bits(u):
     row=physical_trial(case,version,arch,sel,pol,f,templates);j=pol[arch[1][f]];expect=j is not None and f in s[arch[0][j]];row.update(case=name,domain=case['domain'],variant=variant,mask=mask,union=u,prepared=sel,expected=expect);all_trials.append(row);require(row['success']==expect,'concrete recovery disagreement');count+=1;success+=row['success']
   require(variant not in ('old','certified') or n_full==len(P) and success==count,'positive recovery fails')
   summary.append(dict(case=name,domain=case['domain'],variant=variant,mask=mask,cost=0 if old else sum(i['edits'][j]['cost'] for j in bits(mask)),old_maxima=len(P),guaranteed=n_full,trials=count,success=success,failures=count-success));models.append(dict(case=name,variant=variant,ids=arch[0],obs=arch[1],cap=arch[2],budgets=arch[3],policies=policy_records))
  print(name,'calibration',len(cal),'opt',cert['cost'],'mask',cert['mask'],'maxima',len(P),flush=True)
 dump(out/'calibration.json',all_cal);dump(out/'trials.json',all_trials);dump(out/'summary.json',summary);dump(out/'proofs.json',proofs);dump(out/'installed_plans.json',models)
 totals=dict(cases=len(cases),functional_transitions=n,calibration_trials=len(all_cal),calibration_success=sum(x['success'] for x in all_cal),trajectory_trials=len(all_trials),trajectory_success=sum(x['success'] for x in all_trials),certified_trials=sum(x['trials'] for x in summary if x['variant']=='certified'),certified_success=sum(x['success'] for x in summary if x['variant']=='certified'))
 dump(out/'totals.json',totals);print(json.dumps(totals,sort_keys=True))
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);main(ap.parse_args().out)
