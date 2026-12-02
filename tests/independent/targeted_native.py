"""Repeat the first archived certified maximal obligation of each 7D fixture.
This is a targeted regression check, not a full native trial campaign.
"""
from pathlib import Path
import argparse, sys
p=argparse.ArgumentParser();p.add_argument('--phase',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(a.phase.resolve()/'code'))
import native_trials as n
cases=n.read(n.ROOT/'fixtures/design.json');r=n.ROOT/'results/native';plans=n.read(r/'installed_plans.json');proofs=n.read(r/'proofs.json')
templates,transitions=n.prepare_c_templates(a.out);rows=[]
for case in cases:
 name=case['name'];c=proofs[name]['certificate'];v=n.checker.outcome(case['instance'],c);n.require(v['status']=='VERIFIED_OPTIMAL','invalid proof')
 plan=next(x for x in plans if x['case']==name and x['variant']=='certified');pol=plan['policies'][0];u=pol['union'];arch=n.independent_model(case,c['mask']);policy={tuple(k):j for k,j in pol['policy']}
 n.require(pol['guaranteed'],'archived guarantee')
 for f in n.bits(u):
  row=n.physical_trial(case,'updated',arch,pol['prepared'],policy,f,templates);row.update(case=name,domain=case['domain'],union=u);n.require(row['success'],'failed target replay');rows.append(row)
n.dump(a.out/'trials.json',rows);n.dump(a.out/'summary.json',dict(functional_transitions=transitions,scope='first archived certified maximum per case; not full campaign',success=sum(x['success'] for x in rows),targeted_trajectories=len(rows)))
