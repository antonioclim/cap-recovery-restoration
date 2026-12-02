"""Recompute article metrics from archived records; does not execute experiments."""
from pathlib import Path
from collections import defaultdict, Counter
from statistics import median
import argparse, csv, json
p=argparse.ArgumentParser(); p.add_argument('--inputs',type=Path,required=True); p.add_argument('--out',type=Path,required=True); a=p.parse_args(); r=a.inputs; a.out.mkdir(parents=True,exist_ok=True)
def check(b,msg):
 if not b: raise ValueError(msg)
rows=[json.loads(s) for s in (r/'solver_comparison/results/benchmark/trials.jsonl').read_text().splitlines()]; groups=defaultdict(list)
for v in rows: groups[v['name'],v['method']].append(v)
check(len(rows)==1224 and len(groups)==408,'trial design'); check(all(len(x)==3 and {v['rep'] for v in x}=={0,1,2} for x in groups.values()),'reps')
metrics={}; per=[]
for (name,m),xs in sorted(groups.items()):
 st={x['status'] for x in xs}; check(len(st)==1,'mixed '+name+m)
 d={'name':name,'method':m,'stratum':xs[0]['stratum'],'status':xs[0]['status'],'cost':xs[0].get('cost'),'edits':xs[0]['edits']}
 for k in ['total_s','oracle_calls','cuts','cert_bytes','patch_negative_nodes','obstruction_implications','peak_rss_kib']:
  vals=[x[k] for x in xs if x.get(k) is not None]; d[k]=median(vals) if len(vals)==3 else None
 per.append(d); metrics[name,m]=d
ok=lambda d:d['status'] in {'VERIFIED_OPTIMAL','VERIFIED_IMPOSSIBLE'}
methods={}
for m in 'USTNDHE':
 xs=[v for v in per if v['method']==m]; solved=[v for v in xs if ok(v) or v['status'].startswith('NUMERIC_')]; c=Counter(v['status'] for v in xs)
 methods[m]={'statuses':dict(c),'cases':len(xs),'median_ms':1000*median(v['total_s'] for v in solved),'median_rss_mib':median(v['peak_rss_kib'] for v in solved)/1024}
 for k in ['oracle_calls','cuts','cert_bytes','patch_negative_nodes','obstruction_implications']:
  if all(v[k] is not None for v in solved): methods[m][k]=sum(v[k] for v in solved)
paired={}; names=sorted({x['name'] for x in per})
for m in 'STNHE':
 pairs=[(metrics[n,'U'],metrics[n,m]) for n in names if (n,m) in metrics and ok(metrics[n,'U']) and ok(metrics[n,m])]
 check(all((u['status'],u['cost'])==(v['status'],v['cost']) for u,v in pairs),'verdict mismatch '+m)
 paired[m]={'n':len(pairs),'ratio':median(v['total_s']/u['total_s'] for u,v in pairs),'U_faster':sum(u['total_s']<v['total_s'] for u,v in pairs)}
 for k in ['oracle_calls','cuts','cert_bytes','patch_negative_nodes','obstruction_implications']:
  if not all(u[k] is not None and v[k] is not None for u,v in pairs): continue
  paired[m][k]={'U':sum(u[k] for u,v in pairs),'other':sum(v[k] for u,v in pairs),'other_less':sum(v[k]<u[k] for u,v in pairs)}
with (a.out/'paired_times.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['case','stratum','U_ms','H_ms']);w.writerows((n,metrics[n,'U']['stratum'],1000*metrics[n,'U']['total_s'],1000*metrics[n,'H']['total_s']) for n in names)
native=json.loads((r/'concrete_recovery/results/native/trials.json').read_text()); cal=json.loads((r/'concrete_recovery/results/native/calibration.json').read_text()); rep=json.loads((r/'concrete_recovery/results/admission/active_replay.json').read_text()); g=defaultdict(list)
for v in native:g[v['case'],v['variant']].append(v)
summary=json.loads((r/'concrete_recovery/results/native/summary.json').read_text()); by={(x['case'],x['variant']):x for x in summary}
for key,xs in g.items():
 x=by[key];us=defaultdict(list)
 for v in xs:us[v['union']].append(v['success'])
 check((len(xs),sum(v['success'] for v in xs),sum(all(s) for s in us.values()),len(us))==(x['trials'],x['success'],x['guaranteed'],x['old_maxima']),'native '+str(key))
check(len(native)==310 and sum(v['success'] for v in native)==268 and len(cal)==315 and sum(v['success'] for v in cal)==154,'native totals')
check(len(rep)==51 and all(v['success'] for v in rep),'admission replay'); check(sum(x['success'] for x in summary if x['variant']=='certified')==51,'certified totals')
with (a.out/'native_summary.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
res={'trial_rows':len(rows),'pairs':len(groups),'certified_rows':sum(ok(x) for x in rows),'methods':methods,'paired':paired,'native':{'calibrations':len(cal),'calibration_success':sum(v['success'] for v in cal),'trajectories':len(native),'success':sum(v['success'] for v in native),'certified':51,'admission_replay':len(rep)}}
(a.out/'recomputed.json').write_text(json.dumps(res,indent=2,sort_keys=True)+'\n');print(json.dumps(res,indent=2))
