"""Frozen 7D physical fixture design. No measured outcomes enter design."""
import json, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def dump(p,x): p.write_text(json.dumps(x,sort_keys=True,indent=2)+'\n',encoding='utf-8')
def make_model(d,obs,channels,cap,budget,recipes):
 return dict(d=d,obs=obs,rules=[[sum(1<<f for f in recipes[c]['survives']), *recipes[c]['resources']] for c in channels],cap=cap,budgets=budget)
def item(t,v,w): return dict(type=t,value=v,cost=w)
def make_case(name,domain,d,recipes,old_ids,base_ids,old_obs,base_obs,old_cap,base_cap,budget,edit_specs,controls,extra=None):
 edits=[]; implementations=[]
 for t,v,w in edit_specs:
  if t=='rule':
   r=recipes[v]; edits.append(item(t,[sum(1<<f for f in r['survives']),*r['resources']],w));implementations.append(v)
  else: edits.append(item(t,v,w));implementations.append(None)
 return dict(name=name,domain=domain,recipes=recipes,old_ids=old_ids,base_ids=base_ids,implementation=implementations,controls=controls,extra=extra or {},instance=dict(schema='CAP-7B-instance-1',name=name,old=make_model(d,old_obs,old_ids,old_cap,budget,recipes),base=make_model(d,base_obs,base_ids,base_cap,budget,recipes),catalogue=[1<<f for f in range(d)],edits=edits))
def parity(k):
 # Physical channel allocation: one copy per transversal. The fault schedule
 # keeps the channel precisely when the selected fault belongs to its allocation.
 # This is planted coverage, not an empirically inferred industrial fault model.
 recipes={};old=[];base=[]
 for j in range(1<<k):
  c=f'ch{j:02}'; recipes[c]=dict(survives=[2*a+((j>>a)&1) for a in range(k)],resources=[1],kind='source_checkpoint')
  (old if j.bit_count()%2==0 else base).append(c)
 es=[('slot',1,1),('probe',[1,1]+[0]*(2*k-2),1)]+[('rule',c,1) for c in old]
 return make_case(f'C-parity-{k}','C11',2*k,recipes,old,base,[0]*(2*k),[0]*(2*k),1,1,[2],es,{'slot_only':1,'probe_only':2,'rule_only':sum(1<<j for j in range(2,len(es)))})
def ledger():
 x=json.loads((ROOT/'fixtures/ledger_5B.json').read_text());rr={}
 for r in x['recipes']:
  rr[r['id']]=dict(survives=[f for f,files in enumerate(x['fault_survivors']) if r['source'] in files],resources=[1,1],kind=r['id'],source=r['source'])
 ids=[r['id'] for r in x['recipes'][:4]]
 # This is a new joint degradation (capacity + coarsening), not the historic campaign.
 return make_case('SQLite-5B-joint','SQLite',4,rr,ids,ids,[0,1,2,3],[0,0,2,3],4,3,[4,4],[('slot',1,1),('probe',[0,1,0,0],2),('rule','shared_checkpoint',2)],{'slot_only':1,'probe_only':2,'rule_only':4,'slot_probe':3})
def routing():
 # Four paths through a deterministic in-memory graph. For every fault, a
 # specified set of edges is physically removed from the simulated graph.
 # Independent graph deletion table; declared survival below is checked against it.
 rr={f'p{j}':dict(survives=s,resources=[1],kind='route',path=['S',f'R{j}','T']) for j,s in enumerate([[0,1,2],[0,1],[0,2],[1,2]])}
 return make_case('Route-three','Routing simulator',3,rr,['p0'],['p1','p2','p3'],[0]*3,[0]*3,1,1,[2],[('slot',1,1),('probe',[0,0,1],1),('rule','p0',3)],{'slot_only':1,'probe_only':2,'rule_only':4},dict(removed_edges=[[['S','R3']],[['S','R2']],[['S','R1']]]))
def generate(): return [parity(3),parity(4),ledger(),routing()]
if __name__=='__main__':
 p=ROOT/'fixtures/design.json'
 if p.exists(): raise SystemExit('refusing to overwrite frozen design')
 dump(p,generate());print(hashlib.sha256(p.read_bytes()).hexdigest())
