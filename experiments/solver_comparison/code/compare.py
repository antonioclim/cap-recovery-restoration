"""7C producers, using the frozen 7B semantics. All proof acceptance external."""
from time import perf_counter
from collections import defaultdict
import producer as p
import checker as c
from direct_pb import encode

def serial(states):return [[list(a),list(b)] for a,b in sorted(states)]

def boundary(i,meter):
 p.validate(i);old=p.Solver(i['old'],meter);A=p.closure(i['catalogue'],meter);pos={};neg=[]
 for u in sorted(A):
  w=old.solve(u)
  if w is None:neg.append(u)
  else:pos[u]=w
 P=p.antichain(pos,True,meter);N=p.antichain(neg,False,meter);nodes=set()
 for u in N:old.negative(u,nodes)
 return dict(positive=[[x,sorted(pos[x]),list(A[x])] for x in P],negative=N,cover=p.cover_tree(i['catalogue'],P,N,meter),nodes=serial(nodes)),len(A)

class Recovery:
 def __init__(self,i,meter,P):
  self.i=i;self.meter=meter;self.P=P;self.cache={};self.calls=0
 def solver(self,x):
  if x not in self.cache:self.cache[x]=p.Solver(p.patched(self.i,x),self.meter)
  return self.cache[x]
 def query(self,x,u):
  self.calls+=1;self.meter.tick();return self.solver(x).solve(u)
 def test(self,x):
  positive=[]
  for u in self.P:
   w=self.query(x,u)
   if w is None:return u,[]
   positive.append([u,sorted(w)])
  return None,positive
 def metrics(self):return dict(oracle_calls=self.calls,models_queried=len(self.cache))

def cap(i,old,meter,method):
 P=[v[0] for v in old['positive']];R=Recovery(i,meter,P);cost=[e['cost'] for e in i['edits']];full=(1<<len(cost))-1
 cuts=[];negative={};master=p.Master(cost,meter)
 while True:
  opt,x=master.rec(p.minimal_cuts([full^v['y'] for v in cuts]))
  if x is None:status='IMPOSSIBLE';positive=[];break
  failed,positive=R.test(x)
  if failed is None:status='OPTIMAL';break
  y=x
  if method!='N':
   for j in range(len(cost)):
    if not y&(1<<j) and R.query(y|(1<<j),failed) is None:y|=1<<j
  b=failed
  if method in ('S','T'):
   for j in p.indices(failed):
    z=b^(1<<j)
    if method=='T' and not any(q&z==z and q&b!=b for q in P):continue
    if R.query(y,z) is None:b=z
  R.solver(y).negative(b,negative.setdefault(y,set()));cuts.append(dict(anchor=failed,b=b,y=y))
 cert=dict(schema='CAP-7B-proof-1',binding=p.digest(i),old=old,cuts=cuts,patch_negative=[[y,serial(s)] for y,s in sorted(negative.items())],status=status,mask=x,cost=opt,positive=positive,master=master.proof([full^v['y'] for v in cuts],opt))
 return cert,dict(**R.metrics(),cuts=len(cuts),patch_negative_nodes=sum(map(len,negative.values())),master_nodes=len(cert['master'].get('nodes',[])),master_type=cert['master']['type'],obstruction_implications=sum(sum(q&v['b']==v['b'] for q in P) for v in cuts))

def direct(i,P):
 # same frozen formulation; local diagnostic, one-thread HiGHS option forwarded
 import numpy as np
 from scipy.optimize import milp,Bounds,LinearConstraint
 from scipy.sparse import coo_matrix
 import warnings
 t=perf_counter();pb=encode(i,P);encode_s=perf_counter()-t
 n=len(pb.variables);rows=[];cols=[];vals=[];lb=[];ub=[]
 for j,(a,op,b) in enumerate(pb.constraints):
  for k,v in a.items():rows.append(j);cols.append(k-1);vals.append(v)
  lb.append(b);ub.append(b if op=='=' else np.inf)
 A=coo_matrix((np.array(vals,dtype=float),(np.array(rows,dtype=np.int32),np.array(cols,dtype=np.int32))),shape=(len(lb),n)).tocsc()
 v=np.array([pb.objective.get(j+1,0) for j in range(n)],dtype=float)
 with warnings.catch_warnings(record=True) as w:
  warnings.simplefilter('always');t=perf_counter();s=milp(v,integrality=np.ones(n),bounds=Bounds(np.zeros(n),np.ones(n)),constraints=LinearConstraint(A,np.array(lb),np.array(ub)),options={'time_limit':12,'mip_rel_gap':0.0,'threads':1});solve_s=perf_counter()-t
 meta=dict(pb_variables=n,pb_constraints=len(lb),pb_encode_s=encode_s,pb_solve_s=solve_s,pb_status=int(s.status),pb_message=str(s.message),pb_warnings=[str(x.message) for x in w])
 out=dict(status='UNKNOWN',cost=None,mask=None)
 if s.status==2:out['status']='NUMERIC_INFEASIBLE'
 elif s.status==0 and s.x is not None:
  bits=[int(round(x)) for x in s.x]
  if not pb.validate_assignment(bits):out['status']='INVALID_NUMERIC_WITNESS'
  else:out.update(status='NUMERIC_OPTIMAL_WITNESS_VALIDATED',cost=pb.value(bits),mask=sum(1<<j for j,v in enumerate(pb.installed) if bits[v-1]),assignment=bits)
 return out,meta

class Disagreement(Exception):pass

def cost_cover(i,old,meter,method,direct_result=None):
 """Independent master alternative: cost-ordered masks or MILP candidate, then
 prove coverage of all strictly cheaper masks with a binary interval tree.
 No hitting-set recurrence; same local recovery proof primitives as CAP."""
 P=[v[0] for v in old['positive']];R=Recovery(i,meter,P);w=[e['cost'] for e in i['edits']];full=(1<<len(w))-1
 roots={};enum_masks=0;cover_visits=0
 def add(x,u):
  if x not in roots:
   s=set();R.solver(x).negative(u,s);roots[x]=(u,s)
 def price(x):return sum(w[j] for j in p.indices(x))
 if method=='E':
  x=None;positive=[];opt=None
  for _,q in sorted((price(q),q) for q in range(full+1)):
   meter.tick();enum_masks+=1;fail,pos=R.test(q)
   if fail is None:x=q;positive=pos;opt=price(q);break
   add(q,fail)
  if x is None:
   fail,_=R.test(full)
   if fail is None:raise Disagreement('enumeration missed feasible full')
   roots.clear();add(full,fail)
 else:
  if direct_result['status']=='NUMERIC_INFEASIBLE':
   x=opt=None;positive=[];fail,_=R.test(full)
   if fail is None:raise Disagreement('numeric infeasibility contradicted by full patch')
   add(full,fail)
  elif direct_result['status']=='NUMERIC_OPTIMAL_WITNESS_VALIDATED':
   x=direct_result['mask'];opt=direct_result['cost'];fail,positive=R.test(x)
   if fail is not None or opt!=price(x):raise Disagreement('direct assignment not valid in recovery semantics')
  else:raise p.Limit('no direct candidate')
 used=set()
 order=sorted(range(len(w)),key=lambda j:(-w[j],j))
 def visit(lo,rem,depth):
  nonlocal cover_visits
  meter.tick();cover_visits+=1
  if price(lo)>=opt:return ['cost']
  hi=lo|rem
  if hi in roots:used.add(hi);return ['fail',hi]
  # When whole interval is affordable (or a singleton), query its maximal mask.
  if price(hi)<opt:
   fail,_=R.test(hi)
   if fail is None:raise Disagreement('strictly cheaper feasible patch')
   add(hi,fail);used.add(hi);return ['fail',hi]
  if depth==len(order):raise Disagreement('incomplete cost cover')
  j=order[depth];bit=1<<j
  return ['branch',j,visit(lo,rem^bit,depth+1),visit(lo|bit,rem^bit,depth+1)]
 if x is None:tree=['fail',full];used={full};status='IMPOSSIBLE'
 else:tree=visit(0,full,0);status='OPTIMAL'
 cert=dict(schema='CAP-7C-cost-cover-1',binding=p.digest(i),old=old,status=status,mask=x,cost=opt,positive=positive,failures=[[y,roots[y][0],serial(roots[y][1])] for y in sorted(used)],cover=tree)
 return cert,dict(**R.metrics(),enum_masks=enum_masks,cover_visits=cover_visits,patch_negative_nodes=sum(len(roots[y][1]) for y in used),cuts=len(used),master_type='cost_interval')
