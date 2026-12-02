"""Independent archived result coverage, cost and policy audit; no producer import."""
import argparse,json,itertools
from pathlib import Path
import checker as c
import admission as a

def need(x,msg):
 if not x:raise RuntimeError(msg)
def read(p):return json.loads(Path(p).read_text())
def keys(rows,fields):return [tuple(r[f] for f in fields) for r in rows]
def feas(m,u):
 cells=[c.bitset(x) for x in m.cells(u)]
 for k in range(min(m.resources[0],len(m.rules))+1):
  for ss in itertools.combinations(m.rules,k):
   if all(sum(r[1][j] for r in ss)<=v for j,v in enumerate(m.resources)) and all(any(cell<=r[0] for r in ss) for cell in cells):return True
 return False

def main(root):
 root=Path(root);cases=read(root/'fixtures/design.json');r=root/'results/native';cal=read(r/'calibration.json');tr=read(r/'trials.json');pr=read(r/'proofs.json');plans=read(r/'installed_plans.json');summ=read(r/'summary.json');ar=read(root/'results/admission/active_replay.json');att=read(root/'results/admission/admission_results.json');cost_masks=0;frontier_unions=0
 calkeys=keys(cal,['case','version','recipe','fault']);trkeys=keys(tr,['case','variant','union','fault']);rekeys=keys(ar,['case','union','fault']);need(len(set(calkeys))==len(cal) and len(set(trkeys))==len(tr) and len(set(rekeys))==len(ar),'duplicate records');ec=set();et=set();er=set();observed=[]
 for z in cases:
  name=z['name'];i=z['instance'];proof=pr[name]['certificate'];v=c.verify(i,proof);need(v['status']=='VERIFIED_OPTIMAL' and v==pr[name]['verification'],'proof verdict');old,base,cat,edits,cost=c.parse_instance(i);A={0}
  for u in cat:A|={x|u for x in A}
  frontier_unions+=len(A);F=[u for u in A if feas(old,u)];P=sorted(u for u in F if not any(u!=w and u&w==u for w in F));need(P==[x[0] for x in proof['old']['positive']],'old frontier')
  options=sorted((sum(cost[j] for j in c.bitset(mask)),mask) for mask in range(1<<len(cost)));opt=None
  for val,mask in options:
   cost_masks+=1
   if all(feas(c.transform(base,edits,mask),u) for u in P):opt=val;break
  need(opt==proof['cost'],'independent optimal cost')
  supports={}
  for ver,ids in [('old',z['old_ids']),('updated',list(dict.fromkeys(z['base_ids']+[x for x in z['implementation'] if x is not None])))]:
   supports[ver]={}
   for rec in ids:
    rows=[x for x in cal if x['case']==name and x['version']==ver and x['recipe']==rec];ec|={(name,ver,rec,f) for f in range(old.d)};need(sorted(x['fault'] for x in rows)==list(range(old.d)),'calibration coverage');s=[x['fault'] for x in rows if x['success']];need(s==z['recipes'][rec]['survives'] and all(x['success']==x['expected'] for x in rows),'calibration mismatch');supports[ver][rec]=s
  for plan in [x for x in plans if x['case']==name]:
   var=plan['variant'];row=next(x for x in summ if x['case']==name and x['variant']==var);m=old if var=='old' else c.transform(base,edits,row['mask']);support=supports['old' if var=='old' else 'updated'];a.same_model(plan,m,z,support);need(sorted(x['union'] for x in plan['policies'])==P,'plan coverage');full=succ=cnt=0
   for pol in plan['policies']:
    u=pol['union'];fset=c.bitset(u);need(pol['guaranteed']==feas(m,u),'independent feasibility');full+=pol['guaranteed'];choices={tuple(obs):j for obs,j in pol['policy']};need(set(choices)=={tuple(plan['obs'][f]) for f in fset},'observation map');ss=pol['prepared'];need(len(set(ss))==len(ss) and all(0<=j<len(m.rules) for j in ss),'prepared rule indices');need(all(sum(m.rules[j][1][a0] for j in ss)<=v0 for a0,v0 in enumerate(m.resources)),'prepared resources');good=0
    for f in sorted(fset):
     k=(name,var,u,f);et.add(k);x=tr[trkeys.index(k)];idx=choices[tuple(plan['obs'][f])];need(idx is None or idx in ss,'unprepared choice');chosen=None if idx is None else plan['ids'][idx];want=idx is not None and f in m.rules[idx][0];need(x['chosen']==chosen and x['prepared']==ss and x['observation']==plan['obs'][f] and x['success']==x['expected']==want,'trajectory correspondence');good+=want;cnt+=1;succ+=want
     if var=='certified':
      k2=(name,u,f);er.add(k2);rr=ar[rekeys.index(k2)];need(rr['success'] and rr['chosen']==chosen and rr['observation']==x['observation'] and rr['epoch']==1,'activation replay')
    need(bool(good==len(fset))==pol['guaranteed'],'policy full guarantee')
   need((full,cnt,succ,cnt-succ)==(row['guaranteed'],row['trials'],row['success'],row['failures']),'summary mismatch')
   if var=='certified':a.check_plan(z,plan,proof,support)
  observed.append({'case':name,'optimum':opt,'old_maxima':len(P)})
 need(set(calkeys)==ec and set(trkeys)==et and set(rekeys)==er,'record inventory');need(len(att)==40 and sum(x['status']=='ADMITTED' for x in att)==4 and sum(x['status']=='REJECTED_OR_UNKNOWN' for x in att)==36,'gate outcomes')
 return dict(cases=observed,old_unions=frontier_unions,cost_ordered_masks_tested=cost_masks,calibration_records=len(cal),trajectory_records=len(tr),active_replay_records=len(ar),admission_records=len(att))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',default=Path(__file__).resolve().parents[1]);p.add_argument('--out',required=True);args=p.parse_args();q=main(args.root);Path(args.out).write_text(json.dumps(q,sort_keys=True,indent=2)+'\n');print(json.dumps(q,sort_keys=True))
