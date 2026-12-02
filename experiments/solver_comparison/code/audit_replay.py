"""Deterministic, untimed acceptance and independent exhaustive cross-checks.
Invoke against completed benchmark; normal/-O outputs should agree."""
import argparse,copy,hashlib,json,sys,itertools
from pathlib import Path
import producer as p, checker as c, cover_checker as cc
from compare import boundary,cap
from direct_pb import encode
from run_audit import ref_patch,ref_feasible,unions,selected

def require(ok,msg):
 if not ok:raise RuntimeError(msg)

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True)

def identity(i):return hashlib.sha256(canonical({k:v for k,v in i.items() if k!='name'}).encode()).hexdigest()

def audit(root,bench,oldfile):
 corpus=json.loads((root/'corpus/cases.json').read_text());old=json.loads(oldfile.read_text());rows=[json.loads(l) for l in (bench/'trials.jsonl').read_text().splitlines()]
 require(len({identity(r['instance']) for r in corpus})==len(corpus)==60,'corpus duplicates');require(not ({identity(r['instance']) for r in corpus}&{identity(r['instance']) for r in old}),'overlap 7B')
 by={r['instance']['name']:r['instance'] for r in corpus};expected={(name,m,k) for name,i in by.items() for m in 'USTNDH'+('E' if len(i['edits'])<=12 else '') for k in range(3)}
 require(len(rows)==len(expected) and {(r['name'],r['method'],r['rep']) for r in rows}==expected,'trial coverage')
 require(not any(r['status'] in ('ERROR','REJECTED','INVALID_NUMERIC_WITNESS') for r in rows),'unexpected failure; inspect raw rows')
 # Frozen refactoring replays on *every* original 7B certificate.
 for r in old:
  i=r['instance'];m=p.Meter(20_000_000);b,_=boundary(i,m);q,_=cap(i,b,m,'S');require(q==r['certificate'],'7B certificate mismatch '+i['name']);require(c.verify(i,q)['cost']==q['cost'],'historical proof')
 by_status={};replayed=0;direct_count=0;tamper=0;tamper_rejected=0;tamper_unknown=0;frontiers=0;reference_queries=0;reference_candidates=0;reference_cost_cases=0;reference_decisions_by_case=[]
 for name,i in by.items():
  case_rows=[r for r in rows if r['name']==name];results={(r['status'],r['cost']) for r in case_rows if r['status'].startswith('VERIFIED_')};require(len(results)==1,'certificate disagreement or missing '+name);status,cost=next(iter(results));by_status[name]=(status,cost)
  b=None;canon_cert=None
  for m in 'USTNHE':
   path=bench/'objects'/name/m/'certificate.json'
   if not path.exists():continue
   q=c.read_json(path);v=(cc.outcome if m in 'HE' else c.outcome)(i,q)
   require(v['status']==status and v['cost']==cost,'stored cert mismatch '+name+'/'+m);replayed+=1
   if b is None:b=q['old'];canon_cert=q
   require(q['old']==b,'boundary mismatch between methods')
   if m in 'HE':
    attacks=[]
    def add(f):
     z=copy.deepcopy(q);f(z);attacks.append(z)
    add(lambda z:z.update(binding='0'*64));add(lambda z:z.update(cover=['cost'] if cost!=0 else ['fail',(1<<len(i['edits']))-1]));add(lambda z:z.update(cover=['branch',0,['cost'],['cost']])) if cost!=0 else None
    if q['failures']:
     add(lambda z:z.update(failures=[]));add(lambda z:z['failures'][0][2].pop());add(lambda z:z['failures'][0].__setitem__(1,0));add(lambda z:z['failures'][0].__setitem__(0,2**len(i['edits'])))
    if status=='VERIFIED_OPTIMAL':
     add(lambda z:z.update(cost=cost+1));add(lambda z:z.update(cost=True));add(lambda z:z.update(positive=[]))
    for z in attacks:
     if z==q:continue
     t=cc.outcome(i,z);require(t['status'] in ('REJECTED','UNKNOWN'),'tampered proof accepted '+name);tamper+=1;tamper_rejected+=t['status']=='REJECTED';tamper_unknown+=t['status']=='UNKNOWN'
    require(cc.outcome(i,q,1)['status']=='UNKNOWN','budget did not fail closed')
  require(b is not None,'no stored certificate')
  P=[v[0] for v in b['positive']]
  # Independent preparation enumeration for all attainable OLD unions; no recurrence.
  A=unions(i['catalogue']);feasible=[u for u in A if ref_feasible(i['old'],u)];reference_queries+=len(A);rp=sorted(u for u in feasible if not any(u!=v and u&v==u for v in feasible));require(P==rp,'independent old boundary mismatch '+name);frontiers+=1
  # Direct numerical witnesses are exact feasible assignments, not numerical optimality proofs.
  for m in 'DH':
   file=bench/'objects'/name/m/'direct_result.json'
   if not file.exists():continue
   d=json.loads(file.read_text());pb=encode(i,P)
   if d['status']=='NUMERIC_OPTIMAL_WITNESS_VALIDATED':
    require(pb.validate_assignment(d['assignment']) and pb.value(d['assignment'])==cost and status=='VERIFIED_OPTIMAL','numeric witness contradiction');require(all(ref_feasible(ref_patch(i,d['mask']),u) for u in P),'direct witness recovery');reference_queries+=len(P);direct_count+=1
   elif d['status']=='NUMERIC_INFEASIBLE':require(status=='VERIFIED_IMPOSSIBLE','numeric infeasibility contradiction');direct_count+=1
  # Independent global optimum check on prospectively tractable inputs: <=10 edits,
  # <=8 faults. For all other inputs independently test certified chosen patch/full.
  checks=0;mask_checks=0
  if status=='VERIFIED_IMPOSSIBLE':
   require(not all(ref_feasible(ref_patch(i,(1<<len(i['edits']))-1),u) for u in P),'full feasible')
   reference_queries+=len(P) # upper bound only; detailed counter below excludes this estimate
  else:
   for u in P:require(ref_feasible(ref_patch(i,canon_cert['mask']),u),'certified patch not feasible');checks+=1
  if len(i['edits'])<=10 and i['old']['d']<=8:
   w=[e['cost'] for e in i['edits']];found=None
   for value,mask in sorted((sum(w[j] for j in selected(x,len(w))),x) for x in range(1<<len(w))):
    mask_checks+=1;model=ref_patch(i,mask);good=True
    for u in P:
     checks+=1
     if not ref_feasible(model,u):good=False;break
    if good:found=value;break
   require(found==cost,'independent exact optimum mismatch '+name);reference_cost_cases+=1
  reference_candidates+=mask_checks;reference_queries+=checks;reference_decisions_by_case.append(dict(name=name,old_unions=len(A),optimum_exhaustive=len(i['edits'])<=10 and i['old']['d']<=8,masks_tested=mask_checks,exact_patch_queries=checks))
 return dict(corpus_cases=len(corpus),trial_rows=len(rows),historical_7B_exact_replays=len(old),stored_certificates_reverified=replayed,direct_results_checked=direct_count,old_frontiers_independent=frontiers,reference_cost_cases=reference_cost_cases,reference_masks_tested=reference_candidates,reference_decisions_by_case=reference_decisions_by_case,tamper_attempts=tamper,tamper_rejected=tamper_rejected,tamper_unknown=tamper_unknown,results_by_case=by_status)

if __name__=='__main__':
 p0=argparse.ArgumentParser();p0.add_argument('--benchmark',required=True);p0.add_argument('--historical',required=True);p0.add_argument('--out',required=True);a=p0.parse_args();root=Path(__file__).resolve().parents[1];r=audit(root,Path(a.benchmark),Path(a.historical));Path(a.out).write_text(json.dumps(r,sort_keys=True,indent=2)+'\n');print({k:v for k,v in r.items() if k not in ('results_by_case','reference_decisions_by_case')})
