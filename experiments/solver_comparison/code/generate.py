"""Frozen 7C strata; no selection on measured solver results."""
import random,json,hashlib
from pathlib import Path
from run_audit import model,edit,inst,parity_models
SEED=73120261201

def cases():
 r=random.Random(SEED)
 for j in range(10):
  # identical old/base or monotone expansion: cost zero controls
  d=5+j%3; rules=[[r.randrange(1,1<<d),r.randrange(1,4)] for _ in range(4+j%4)]
  old=model(d,[r.randrange(3) for _ in range(d)],rules,2,[5]);base=json.loads(json.dumps(old))
  if j%2:base['cap']+=1
  es=[edit('rule',[r.randrange(1,1<<d),1],r.randrange(0,5)) for _ in range(6+j%4)]
  yield 'control',inst(f'C-control-{j:02}',old,base,es)
 for j in range(10):
  # weighted set-cover obligations; positive cost, complete catalogue
  d=5+j%4; old=model(d,[0]*d,[[1<<f,1] for f in range(d)],1,[1]);base=model(d,[0]*d,[],1,[1]);es=[edit('rule',[1<<f,1],r.randrange(1,7)) for f in range(d)]
  for _ in range(4+j%3):es.append(edit('rule',[r.randrange(1,1<<d),1],r.randrange(2,10)))
  r.shuffle(es)
  yield 'weighted',inst(f'C-weighted-{j:02}',old,base,es)
 for j in range(10):
  # impossible due to missing individual support or irreducible combined ambiguity
  d=4+j%4;full=(1<<d)-1;old=model(d,[0]*d,[[full,1]],1,[2]);base=model(d,[0]*d,[[full^1,1]],1,[2]);es=[]
  if j%2==0:
   for _ in range(6+j%4):es.append(edit('rule',[r.randrange(1,1<<(d-1))<<1,1],r.randrange(0,6)))
   es.extend([edit('slot',1,1),edit('probe',[r.randrange(2) for _ in range(d)],1)])
  else:
   # full support not offered, observations unchanged
   es=[edit('rule',[full^(1<<f),1],r.randrange(1,5)) for f in range(d)] + [edit('slot',1,1),edit('budget',[1],1)]
  yield 'impossible',inst(f'C-impossible-{j:02}',old,base,es)
 for j in range(10):
  # complementary parity; shuffled edits, heterogeneous costs, two budget levels
  k=3+j%2;old,base,even,odd,probe=parity_models(k)
  base['budgets']=[1] if j%3==0 else [2]
  es=[edit('slot',1,r.randrange(1,4)),edit('probe',probe,r.randrange(1,4))]
  if j%3==0:es.append(edit('budget',[1],r.randrange(1,4)))
  es.extend(edit('rule',[u,1],r.randrange(1,5)) for u in even)
  es.append(edit('probe',[0]*(2*k),r.randrange(0,2)));r.shuffle(es)
  yield 'complementary',inst(f'C-complement-{j:02}',old,base,es)
 for j in range(10):
  # overlapping/duplicate catalogue with planted shared fault obstruction
  d=5+j%3;oldrules=[[1| (1<<f) | (1<<((f%(d-1))+1)),1] for f in range(1,d)];old=model(d,[0]*d,oldrules,1,[2]);base=model(d,[0]*d,[[a&~1,b] for a,b in oldrules],1,[2]);cat=[v[0] for v in oldrules]+[0,oldrules[0][0],1<<r.randrange(1,d)]
  es=[edit('rule',v[:],r.randrange(1,6)) for v in oldrules]+[edit('rule',[(1<<d)-1,1],r.randrange(3,10)),edit('slot',1,1),edit('probe',[r.randrange(2) for _ in range(d)],1),edit('rule',[1,1],1)];r.shuffle(es)
  yield 'overlap',inst(f'C-overlap-{j:02}',old,base,es,cat)
 for j in range(10):
  # size stress: larger parity cases or weighted cover with redundant edits
  if j<5:
   k=5+(j==4);old,base,even,odd,probe=parity_models(k);es=[edit('slot',1,2),edit('probe',probe,2)]
   es += [edit('rule',[u,1],r.randrange(1,5)) for u in even[:min(len(even),10+j*3)]]
   while len(es)<14+j*2:es.append(edit('probe',[0]*(2*k),r.randrange(0,3)))
  else:
   d=8+(j-5);old=model(d,[0]*d,[[1<<f,1] for f in range(d)],1,[1]);base=model(d,[0]*d,[],1,[1]);es=[edit('rule',[1<<f,1],r.randrange(1,5)) for f in range(d)]
   while len(es)<14+(j-5)*2:es.append(edit('rule',[r.randrange(1,1<<d),1],r.randrange(1,9)))
  r.shuffle(es)
  yield 'scale',inst(f'C-scale-{j:02}',old,base,es)
if __name__=='__main__':
 import sys
 p=Path(sys.argv[1]); data=[{'stratum':s,'instance':i} for s,i in cases()];p.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n');print(len(data),hashlib.sha256(p.read_bytes()).hexdigest())
