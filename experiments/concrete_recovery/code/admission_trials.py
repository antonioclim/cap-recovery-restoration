"""Stage, reject hostile changes, admit exact plans, then execute from CURRENT."""
import argparse, copy, json, shutil,tempfile
from pathlib import Path
import admission as a
import checker
import native_trials as n

def run(out,native):
 out=Path(out);out.mkdir(parents=True,exist_ok=False);native=Path(native)
 cases=n.read(n.ROOT/'fixtures/design.json');proofs=n.read(native/'proofs.json');plans=n.read(native/'installed_plans.json');cal=n.read(native/'calibration.json');results=[];replay=[]
 for case in cases:
  name=case['name'];c=proofs[name]['certificate'];plan=next(x for x in plans if x['case']==name and x['variant']=='certified');support={}
  for r in case['recipes']:
   rows=[x for x in cal if x['case']==name and x['version']=='updated' and x['recipe']==r]
   if rows:
    n.require(sorted(x['fault'] for x in rows)==list(range(case['instance']['base']['d'])),'incomplete calibration');support[r]=[x['fault'] for x in rows if x['success']]
  # Trusted artifact hashes come from the executed, locally generated fixtures, not from packet claims.
  with tempfile.TemporaryDirectory(prefix='cap7d-admission-') as td:
   root=Path(td);stage=root/'candidate';stage.mkdir();artifact_sources={}
   if case['domain']=='C11':artifact_sources={'live.c':native/'compiled_sources/updated.c','live.exe':native/'compiled_sources/updated.exe','recover_worker.py':n.ROOT/'code/recover_worker.py'}
   elif case['domain']=='SQLite':artifact_sources={'ledger_service.py':n.ROOT/'code/historical/ledger_service.py','recover_worker.py':n.ROOT/'code/recover_worker.py'}
   else:artifact_sources={'design.json':n.ROOT/'fixtures/design.json'}
   hashes={k:a.h(p) for k,p in artifact_sources.items()};old={'case':name,'epoch':0,'old_model':case['instance']['old'],'catalogue':case['instance']['catalogue']};ch=a.h(native/'calibration.json')
   def reset():
    a.dump(root/'CURRENT.json',old);a.dump(stage/'proof.json',c);a.dump(stage/'plan.json',plan)
    for k,p in artifact_sources.items():shutil.copy2(p,stage/k)
    a.dump(stage/'packet.json',{'case':name,'active':old,'instance':case['instance'],'calibration_sha256':ch,'artifacts':hashes,'proof_sha256':a.h(stage/'proof.json'),'plan_sha256':a.h(stage/'plan.json')})
   def change(file,fun,refresh=None):
    p=stage/file;x=a.read(p);fun(x);a.dump(p,x)
    if refresh:
     packet=a.read(stage/'packet.json');packet[refresh]=a.h(p);a.dump(stage/'packet.json',packet)
   def attack(tag,mutate,limit=20_000_000):
    reset();mutate();before=(root/'CURRENT.json').read_bytes()
    try:a.activate(root,case,support,old,hashes,ch,limit)
    except (ValueError,checker.Invalid,checker.Limit,KeyError,TypeError) as e:reason=str(e)
    else:raise RuntimeError('accepted attack '+name+' '+tag)
    n.require((root/'CURRENT.json').read_bytes()==before,'active changed on rejection');results.append(dict(case=name,test=tag,status='REJECTED_OR_UNKNOWN',reason=reason))
   attack('stale active',lambda:a.dump(root/'CURRENT.json',dict(old,epoch=99)))
   attack('wrong instance',lambda:change('packet.json',lambda x:x['instance']['base'].__setitem__('cap',999)))
   attack('wrong calibration',lambda:change('packet.json',lambda x:x.__setitem__('calibration_sha256','0'*64)))
   attack('changed artifact',lambda:(stage/next(iter(hashes))).write_bytes(b'changed'))
   attack('tampered proof with fresh hash',lambda:change('proof.json',lambda x:x.__setitem__('cost',0),'proof_sha256'))
   attack('missing policy with fresh hash',lambda:change('plan.json',lambda x:x['policies'].pop(),'plan_sha256'))
   attack('wrong recipe order with fresh hash',lambda:change('plan.json',lambda x:x['ids'].reverse(),'plan_sha256'))
   attack('incomplete observation policy with fresh hash',lambda:change('plan.json',lambda x:x['policies'][0]['policy'].pop(),'plan_sha256'))
   attack('proof budget exhausted',lambda:None,1)
   reset();new=a.activate(root,case,support,old,hashes,ch);n.require(a.read(root/'CURRENT.json')==new,'activation pointer');results.append(dict(case=name,test='valid activation',status='ADMITTED',reason='verified optimal proof and complete concrete plan'))
   active=root/new['stage'];p=a.read(active/'plan.json');n.require(a.h(active/'packet.json')==new['packet_sha256'] and a.h(active/'plan.json')==new['plan_sha256'],'active binding')
   # C11 uses the staged executable/source. SQLite worker imports the same pinned runtime files.
   templates={'updated':(active/'live.c',active/'live.exe')} if case['domain']=='C11' else {}
   if case['domain']!='C11':
    for k,src in artifact_sources.items():n.require(a.h(src)==a.h(active/k),'runtime/stage mismatch')
   arch=(p['ids'],[tuple(x) for x in p['obs']],p['cap'],p['budgets'])
   for row in p['policies']:
    policy={tuple(k):v for k,v in row['policy']}
    for f in n.bits(row['union']):
     trial=n.physical_trial(case,'updated',arch,row['prepared'],policy,f,templates);n.require(trial['success'],'active recovery failed');trial.update(case=name,union=row['union'],epoch=new['epoch']);replay.append(trial)
   dest=out/name;dest.mkdir();shutil.copy2(root/'CURRENT.json',dest/'CURRENT.json');shutil.copytree(stage,dest/'candidate')
 n.dump(out/'admission_results.json',results);n.dump(out/'active_replay.json',replay);print(json.dumps({'admitted':sum(x['status']=='ADMITTED' for x in results),'rejected_or_unknown':sum(x['status']!='ADMITTED' for x in results),'active_replays':len(replay),'successful':sum(x['success'] for x in replay)},sort_keys=True))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--native',required=True);x=p.parse_args();run(x.out,x.native)
