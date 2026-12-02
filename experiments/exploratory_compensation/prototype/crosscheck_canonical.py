"""Cross-check new pilot against frozen canonical 5B solver + 6A hardened checker.
Run from a private workspace with a read-only copy of canonical inputs; no activation.
"""
import argparse, sys, json
from pathlib import Path
from experiment import require, patch, subsets, oracle
p=argparse.ArgumentParser();p.add_argument('--history',required=True);p.add_argument('--certificates',required=True);p.add_argument('--out',required=True);a=p.parse_args()
h=Path(a.history).resolve();sys.path[:0]=[str(h/'checker_hardening/audit/hardening'),str(h/'boundary_benchmark')]
import model,checker
pairs=json.loads(Path(a.certificates).read_text());count=0;positive=negative=0
for obj in pairs:
    inst=obj['instance']; edits=inst['edits']
    for mask in subsets(len(edits)):
        m=patch(inst['base'],edits,mask)
        cm={'d':m['d'],'rules':m['rules'],'cap':min(m['cap'],len(m['rules'])),'budget':m['budgets'],'obs':m['obs']}
        for u in subsets(cm['d']):
            decision,proof,_=model.solve(cm,u,proof=True)
            require(decision==oracle(m,u),'canonical model disagreement')
            require(checker.verify(cm,u,proof)==decision,'canonical certificate disagreement')
            count+=1;positive+=decision;negative+=not decision
report={'cases':len(pairs),'decisions':count,'positive':positive,'negative':negative,'solver':str(Path(model.__file__).relative_to(h)),'checker':str(Path(checker.__file__).relative_to(h)),'scope':'offline finite semantics; no native activation; cap clamped to rule count (semantically neutral)'}
Path(a.out).write_text(json.dumps(report,indent=2)+'\n');print(report)
