"""Cross-check direct integer formulation on the 7B correctness suite.
Not an empirical performance comparison; no timing, no numeric UNSAT accepted as proof.
"""
import argparse,csv,json,sys
from pathlib import Path
import direct_pb
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'kernel'))
import checker

def require(c,s):
    if not c:raise RuntimeError(s)

p=argparse.ArgumentParser();p.add_argument('--certificates',default=str(ROOT/'results/normal/certificates.json'));p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
records=json.loads(Path(a.certificates).read_text());rows=[];witnesses=[]
for r in records:
    i=r['instance'];c=r['certificate'];v=checker.verify(i,c);P=[x[0] for x in c['old']['positive']];pb=direct_pb.encode(i,P);result=direct_pb.diagnostic(pb)
    if c['status']=='OPTIMAL':
        require(result['status']=='NUMERIC_OPTIMAL_WITNESS_VALIDATED' and result['objective']==c['cost'],i['name']+' numeric/formal mismatch: '+str(result))
        witnesses.append(dict(name=i['name'],assignment=result['assignment'],mask=result['mask'],cost=result['objective']))
    else:require(result['status']=='NUMERIC_INFEASIBLE',i['name']+' infeasibility mismatch: '+str(result))
    rows.append(dict(name=i['name'],certified=c['status'],certified_cost=c['cost'],numeric_status=result['status'],numeric_cost=result['objective'],variables=len(pb.variables),constraints=len(pb.constraints)))
    if i['name'] in ('triangle integer packing gap','parity mixed edits k=3','joint probe slot and resource expansions','24 interchangeable edits'):
        f=out/(i['name'].replace(' ','_').replace('=','_')+'.opb');f.write_text(pb.opb(),encoding='ascii')
        f.with_suffix('.variables.json').write_text(json.dumps({f'x{j+1}':x for j,x in enumerate(pb.variables)},indent=2)+'\n')
with (out/'direct_diagnostic.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
(out/'direct_witnesses.json').write_text(json.dumps(witnesses,sort_keys=True,indent=2)+'\n')
import scipy,numpy
report=dict(cases=len(rows),positive=len(witnesses),numeric_infeasible=len(rows)-len(witnesses),concordant=len(rows),max_variables=max(x['variables'] for x in rows),max_constraints=max(x['constraints'] for x in rows),scipy=scipy.__version__,numpy=numpy.__version__,scope='diagnostic numerical solver; integer assignment checked, optimality and impossibility certified by the separate CAP proof; P supplied from verified boundary; no performance comparison')
(out/'summary.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');print(json.dumps(report,indent=2,sort_keys=True))
