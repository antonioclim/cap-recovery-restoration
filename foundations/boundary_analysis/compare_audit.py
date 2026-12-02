"""Compare reproducible outputs; exclude elapsed times and alternate valid MILP witnesses."""
import csv,sys,json
from pathlib import Path
if len(sys.argv)!=3:raise RuntimeError('usage: python compare_audit.py CANONICAL_AUDIT REPRODUCED_AUDIT')
a,b=map(Path,sys.argv[1:]); exact=['regressions_recount.csv','catalogue_sensitivity.csv','boundary_obligations.csv','boundary_checks.json']
for n in exact:
    # Normalise CSV line endings only, allowing equivalent Windows output.
    if (a/n).read_text(encoding='utf-8')!=(b/n).read_text(encoding='utf-8'):raise RuntimeError(n+' mismatch')
keys=['records','losses','loss_by_stratum_order','milp_checks','milp_unknown','milp_mismatches','dedup_changes_loss_count','boundary_old_attainable_total','boundary_obligations_total','status']
x,y=[json.loads((d/'audit_summary.json').read_text()) for d in (a,b)]
if any(x[k]!=y[k] for k in keys):raise RuntimeError('summary mismatch')
keys=['stratum','record','role','mask','expected','milp_feasible','status']
def decisions(d):return [[r[k] for k in keys] for r in csv.DictReader((d/'milp_checks.csv').open(encoding='utf-8'))]
if decisions(a)!=decisions(b):raise RuntimeError('MILP decisions mismatch')
print('PASS four deterministic outputs, summary decisions and 286 MILP outcomes; times and alternative valid witnesses excluded')
