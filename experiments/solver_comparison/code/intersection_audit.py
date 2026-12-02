"""Exploratory evidence-extraction audit. Does not change frozen primary methods."""
import argparse,csv,json,random
from pathlib import Path
from run_audit import model,inst,edit,ref_feasible,selected
from compare import boundary,Recovery
import producer as p, checker as c

def require(ok,msg):
 if not ok:raise RuntimeError(msg)

def exact_intersections(B,P):
 domain={B}
 for q in P:domain.update({z&q for z in domain})
 return domain

def coverage(B,P):return sum(B&q==B for q in P)

def run(i,Y,B,P):
 require(not ref_feasible(__import__('run_audit').ref_patch(i,Y),B),'anchor not negative')
 m=p.Meter(5_000_000);R=Recovery(i,m,P)
 def extraction(method):
  b=B;start=R.calls
  if method in ('S','T'):
   for j in p.indices(B):
    z=b^(1<<j)
    if method=='T' and coverage(z,P)<=coverage(b,P):continue
    if R.query(Y,z) is None:b=z
  elif method=='I':
   for q in P:
    if b&q==b:continue
    if R.query(Y,b&q) is None:b&=q
  elif method=='X':
   for z in sorted(exact_intersections(B,P),key=lambda q:(-coverage(q,P),-q.bit_count(),q)):
    if R.query(Y,z) is None:b=z;break
  qs=R.calls-start;nodes=set();R.solver(Y).negative(b,nodes)
  from compare import serial
  v=c.parse_instance(i);cm=c.transform(v[1],v[3],Y);c.check_negative(cm,[b],serial(nodes),c.Work(20_000_000))
  if method=='I':require(all(q&b==b or ref_feasible(__import__('run_audit').ref_patch(i,Y),b&q) for q in P),'not saturated')
  return dict(method=method,obstruction=b,anchors=coverage(b,P),queries=qs,proof_nodes=len(nodes))
 out=[extraction(method) for method in ('U','S','T','I','X')];require(out[-1]['anchors']>=max(q['anchors'] for q in out),'exact maximum mismatch');return out

def fixtures():
 # C3 explicit counterexamples in declared order of anchors (not sorted by mask).
 for name,P,rules,d in [('immediate-gain-trap',[7,25],[[2],[4],[8],[16]],5),('greedy-cardinality-trap',[7,11,21,37],[[1],[2],[4],[8],[16],[32]],6)]:
  old=model(d,[0]*d,[[u] for u in P],1,[]);base=model(d,[0]*d,rules,1,[]);yield inst(name,old,base,[]),0,P[0],P
 r=random.Random(73120261203)
 for j in range(24):
  # old maxima constant size with a planted common missing singleton or pair
  d=7+j%3;k=4;common=1 if j%2==0 else 3
  pool=[x for x in range(1<<d) if x.bit_count()==k and x&common==common];P=r.sample(pool,min(4+j%5,len(pool)))
  old=model(d,[0]*d,[[u] for u in P],1,[])
  if common==1:rules=[[u&~common] for u in P]
  else:rules=[[u^(1<<q)] for u in P for q in (0,1)]
  base=model(d,[0]*d,rules,1,[]);yield inst(f'anchor-constructed-{j:02}',old,base,[]),0,P[0],P

def main():
 a=argparse.ArgumentParser();a.add_argument('--out',required=True);args=a.parse_args();rows=[]
 for i,Y,B,P in fixtures():
  sec,_=boundary(i,p.Meter(5_000_000));require(set(P)=={v[0] for v in sec['positive']},'old maxima');
  for v in run(i,Y,B,P):rows.append(dict(name=i['name'],**v))
 out=Path(args.out);out.parent.mkdir(parents=True,exist_ok=True)
 with out.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 print(len(rows),'rows')
if __name__=='__main__':main()
