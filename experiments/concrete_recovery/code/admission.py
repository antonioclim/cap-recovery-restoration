"""Local, trusted-workspace admission gate. Independent of proof producer.
A finite-model proof is insufficient until the candidate and active version are bound,
and the complete policy is checked against the trusted measured correspondence.
No claim against a concurrent writer, malicious executable, or dishonest calibration.
"""
import hashlib,json,os
from pathlib import Path
import checker

def need(ok,msg):
 if not ok: raise ValueError(msg)
def read(p):return checker.read_json(p)
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
def equal(a,b):return canon(a)==canon(b)
def dump(p,x):Path(p).write_text(canon(x)+'\n',encoding='utf-8')
def same_model(plan,model,case,support):
 need(type(plan['ids']) is list and len(set(plan['ids']))==len(plan['ids']),'recipe identifiers')
 labels=plan['obs'];need(type(labels) is list and len(labels)==model.d,'observation dimensions')
 groups={frozenset(j for j,x in enumerate(labels) if equal(x,l)) for l in labels}
 need(groups==set(model.groups),'observation partition')
 need(equal([plan['cap'],*plan['budgets']],list(model.resources)),'resources')
 rules=tuple((frozenset(support[r]),(1,*case['recipes'][r]['resources'])) for r in plan['ids'])
 need(rules==model.rules,'concrete rules')

def check_plan(case,plan,cert,support):
 i=case['instance'];old,base,cat,edits,cost=checker.parse_instance(i);m=checker.transform(base,edits,cert['mask'])
 need(set(plan)=={'case','variant','ids','obs','cap','budgets','policies'} and plan['case']==case['name'] and plan['variant']=='certified','plan identity')
 ids=list(case['base_ids']);labels=[[x] for x in i['base']['obs']]
 for j,e in enumerate(i['edits']):
  if not (cert['mask']>>j)&1:continue
  if e['type']=='rule':ids.append(case['implementation'][j])
  if e['type']=='probe':labels=[l+[e['value'][f]] for f,l in enumerate(labels)]
 need(equal(plan['ids'],ids) and equal(plan['obs'],labels),'installed mechanisms or observation map changed')
 same_model(plan,m,case,support)
 expected=dict(cert['positive']);seen=set()
 for row in plan['policies']:
  need(set(row)=={'union','prepared','policy','guaranteed'} and row['guaranteed'] is True,'policy fields')
  u=row['union'];need(type(u) is int and u in expected and u not in seen,'obligation identity');seen.add(u)
  need(equal(row['prepared'],expected[u]),'prepared set differs from certificate');m.witness(u,row['prepared'],checker.Work(20_000_000))
  cells={tuple(plan['obs'][f]):frozenset(g for g in checker.bitset(u) if plan['obs'][g]==plan['obs'][f]) for f in checker.bitset(u)};policy={}
  for obs,j in row['policy']:
   k=tuple(obs);need(k in cells and k not in policy,'policy observation');need(type(j) is int and j in row['prepared'],'unprepared action');need(cells[k]<=m.rules[j][0],'action fails on cell');policy[k]=j
  need(set(policy)==set(cells),'incomplete policy')
 need(seen==set(expected),'incomplete obligation coverage')

def activate(root,case,support,old_record,artifact_hashes,calibration_hash,limit=20_000_000):
 root=Path(root);cur=root/'CURRENT.json';candidate=root/'candidate';record=read(cur)
 need(equal(record,old_record),'active version or architecture changed')
 need(not candidate.is_symlink() and candidate.is_dir(),'candidate directory')
 packet=read(candidate/'packet.json');cert=read(candidate/'proof.json');plan=read(candidate/'plan.json')
 need(set(packet)=={'case','active','instance','calibration_sha256','artifacts','proof_sha256','plan_sha256'},'packet fields')
 need(packet['case']==case['name'] and equal(packet['active'],old_record) and equal(packet['instance'],case['instance']),'stale contract or wrong instance')
 need(packet['calibration_sha256']==calibration_hash,'calibration binding')
 need(equal(packet['artifacts'],artifact_hashes),'artifact binding')
 need(set(p.name for p in candidate.iterdir())=={'packet.json','proof.json','plan.json',*artifact_hashes},'candidate inventory')
 for name,v in artifact_hashes.items():
  f=candidate/name;need(not f.is_symlink() and f.is_file() and h(f)==v,'staged artifact mismatch: '+name)
 need(h(candidate/'proof.json')==packet['proof_sha256'] and h(candidate/'plan.json')==packet['plan_sha256'],'packet digests')
 result=checker.outcome(case['instance'],cert,max_work=limit)
 need(result['status']=='VERIFIED_OPTIMAL','certificate '+result['status'])
 check_plan(case,plan,cert,support)
 # Single writer, same filesystem. This is atomic visibility, not crash durability.
 new={'case':case['name'],'epoch':old_record['epoch']+1,'stage':'candidate','packet_sha256':h(candidate/'packet.json'),'plan_sha256':h(candidate/'plan.json')}
 temp=root/'CURRENT.next';dump(temp,new);os.replace(temp,cur)
 return new
