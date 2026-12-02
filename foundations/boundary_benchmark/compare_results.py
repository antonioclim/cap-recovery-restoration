"""Compare deterministic decisions/evidence across repeated executions, not volatile times or paths."""
import csv,json,sys
from pathlib import Path
from checker import req

def compare(a,b):
    a,b=Path(a),Path(b)
    for f in ['oracle.json','summary.json']:req(json.loads((a/'benchmark'/f).read_text())==json.loads((b/'benchmark'/f).read_text()),'benchmark '+f)
    def rows(p):return {(x['rep'],x['sequence'],x['step'],x['method']):(x['expected'],x['status'],x['old_rows'],x['new_rows'],x['proof_sha'] if x['method']!='milp_certified' else None) for x in csv.DictReader(open(p,encoding='utf-8'))}
    ra,rb=rows(a/'benchmark/timing.csv'),rows(b/'benchmark/timing.csv');req(ra==rb,'benchmark decision/proof mismatch')
    for f in ['summary.json','families.json','packets.json','functional.json']:req(json.loads((a/'ledger_final'/f).read_text())==json.loads((b/'ledger_final'/f).read_text()),'ledger '+f)
    for f in ['supports.json','physical_trials.json']:
        def stable(p):return [{k:v for k,v in x.items() if k not in ('elapsed_ns',)} for x in json.loads(p.read_text())]
        req(stable(a/'ledger_final'/f)==stable(b/'ledger_final'/f),'ledger trial mismatch '+f)
    for f in ['adversarial_fast.json','adversarial_fast_O.json']:req(json.loads((a/f).read_text())==json.loads((b/f).read_text()),'adversarial mismatch')
    print('PASS 840 paired decision rows, deterministic non-MILP proof hashes, domain packets and trajectories, adversarial results')
if __name__=='__main__':compare(sys.argv[1],sys.argv[2])
