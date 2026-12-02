"""Exact deterministic comparison on same compiler/platform; do not compare wall times/RSS."""
import argparse,csv,json,hashlib
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('a');ap.add_argument('b');args=ap.parse_args();a,b=Path(args.a),Path(args.b)
ignore={'native_timing.json','verification_timing.csv','native_frontier.csv','scaling_timing.csv','scaling_memory.csv','context_scaling.csv','upstream_verify.txt','offline_verify.json','offline_verify_optimized.json','fresh_native_verify.json','reproduction.txt'}
def hashes(root):return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and p.name not in ignore}
x,y=hashes(a),hashes(b)
if x!=y:raise SystemExit('DETERMINISTIC DIFF '+str([k for k in sorted(x.keys()|y.keys()) if x.get(k)!=y.get(k)]))
for file,columns in [('context_scaling.csv',{'quotient_ns','mobius_ns','antichain_cover_ns'}),('scaling_timing.csv',{'setup_ns','search_ns','check_ns'}),('scaling_memory.csv',{'python_peak_bytes'}),('native_frontier.csv',{'batch_median_ns','rss_kib','verification_median_ns','pareto_all','pareto_admissible'})]:
    def data(root):return [{k:v for k,v in row.items() if k not in columns} for row in csv.DictReader(open(root/file,encoding='utf-8'))]
    if data(a)!=data(b):raise SystemExit('NON-TIMING CSV DIFF '+file)
print('DETERMINISTIC PASS',len(x),'files; 4 CSVs deterministic columns identical')
