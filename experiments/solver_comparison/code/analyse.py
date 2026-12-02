"""Summarise predeclared primary benchmark. All trial rows retained separately."""
import argparse,csv,json,statistics,collections
from pathlib import Path
M=list('USTNDHE')

def med(v):return statistics.median(v) if v else None

def write_csv(path,rows):
 if not rows:return
 keys=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

def main():
 p=argparse.ArgumentParser();p.add_argument('--benchmark',required=True);p.add_argument('--out',required=True);a=p.parse_args();d=Path(a.benchmark);o=Path(a.out);o.mkdir(parents=True,exist_ok=True)
 rows=[json.loads(l) for l in (d/'trials.jsonl').read_text().splitlines()];groups=collections.defaultdict(list)
 for r in rows:groups[r['name'],r['method']].append(r)
 case=[]
 for (name,m),xs in sorted(groups.items()):
  statuses=sorted({x['status'] for x in xs});complete=len(xs)==3 and len(statuses)==1 and (statuses[0].startswith('VERIFIED_') or statuses[0].startswith('NUMERIC_'))
  q=dict(name=name,stratum=xs[0]['stratum'],method=m,repetitions=len(xs),status=statuses[0] if len(statuses)==1 else 'MIXED:'+';'.join(statuses),complete=complete,cost=xs[0]['cost'] if complete else None,edits=xs[0]['edits'],faults=xs[0]['faults'],process_elapsed_s=xs[0]['process_elapsed_s'])
  for k in ('total_s','boundary_s','boundary_verify_s','produce_s','serialize_parse_s','proof_verify_s','cert_bytes','witness_bytes','oracle_calls','models_queried','cuts','patch_negative_nodes','master_nodes','obstruction_implications','work_units','boundary_work','boundary_bytes','old_maxima','attainable_unions','pb_variables','pb_constraints','pb_encode_s','pb_solve_s','enum_masks','cover_visits'):
   v=[x[k] for x in xs if x.get(k) is not None];q[k]=med(v) if len(v)==len(xs) else None
  q['peak_rss_kib']=max((x.get('peak_rss_kib',0) for x in xs),default=0)
  t=[x['total_s'] for x in xs if x.get('total_s') is not None];q['min_total_s']=min(t) if t else None;q['max_total_s']=max(t) if t else None;q['time_spread_ratio']=max(t)/min(t) if len(t)==3 and min(t)>0 else None
  case.append(q)
 write_csv(o/'case_medians.csv',case)
 sums=[]
 for m in M:
  for stratum in ['ALL']+sorted({r['stratum'] for r in case}):
   a=[r for r in case if r['method']==m and (stratum=='ALL' or r['stratum']==stratum)];b=[r for r in a if r['complete']];
   if not a:continue
   q=dict(method=m,stratum=stratum,cases=len(a),complete=len(b),verified_optimal=sum(r['status']=='VERIFIED_OPTIMAL' for r in a),verified_impossible=sum(r['status']=='VERIFIED_IMPOSSIBLE' for r in a),numeric_optimal=sum(r['status']=='NUMERIC_OPTIMAL_WITNESS_VALIDATED' for r in a),numeric_infeasible=sum(r['status']=='NUMERIC_INFEASIBLE' for r in a),unknown_or_mixed=len(a)-len(b))
   for k in ('total_s','boundary_s','boundary_verify_s','produce_s','serialize_parse_s','proof_verify_s','cert_bytes','witness_bytes','oracle_calls','cuts','patch_negative_nodes','work_units','peak_rss_kib','pb_variables','pb_constraints','time_spread_ratio'):
    v=[r[k] for r in b if r[k] is not None];q['median_'+k]=med(v);q['sum_'+k]=sum(v) if v else None
   sums.append(q)
 write_csv(o/'method_summary.csv',sums)
 pairs=[];by={(r['name'],r['method']):r for r in case};names=sorted({r['name'] for r in case})
 for comparator in 'STNHED':
  for stratum in ['ALL']+sorted({r['stratum'] for r in case}):
   matched=[]
   for name in names:
    u=by.get((name,'U'));v=by.get((name,comparator))
    if not u or not v or not u['complete'] or not v['complete'] or (stratum!='ALL' and u['stratum']!=stratum):continue
    matched.append((u,v))
   if not matched:continue
   q=dict(reference='U',comparator=comparator,stratum=stratum,paired_cases=len(matched),equal_proof_obligations=comparator!='D')
   for k in ('total_s','produce_s','proof_verify_s','cert_bytes','oracle_calls','cuts','patch_negative_nodes','obstruction_implications','peak_rss_kib'):
    z=[(u[k],v[k]) for u,v in matched if u[k] is not None and v[k] is not None];
    if not z:continue
    q[k+'_U_sum']=sum(x for x,y in z);q[k+'_other_sum']=sum(y for x,y in z);q[k+'_ratio_other_over_U']=med([y/x for x,y in z if x>0]);q[k+'_other_less']=sum(y<x for x,y in z);q[k+'_equal']=sum(y==x for x,y in z);q[k+'_other_more']=sum(y>x for x,y in z)
   pairs.append(q)
 write_csv(o/'paired_summary.csv',pairs)
 # Deterministic proof extraction invariance on joint completed U/S/T cases.
 seq=[]
 for name in names:
  paths=[d/'objects'/name/m/'certificate.json' for m in 'UST']
  if all(p.exists() for p in paths):
   proofs=[json.loads(p.read_text()) for p in paths];s=[[(c['anchor'],c['y']) for c in q['cuts']] for q in proofs];seq.append(dict(name=name,same=s[0]==s[1]==s[2],cuts=len(s[0])))
 write_csv(o/'cut_sequence_check.csv',seq)
 # Save machine-readable summary; the full csv rows provide audit trail.
 r=dict(rows=len(rows),cases=len(names),method_cases=len(case),all_status_counts=dict(collections.Counter(x['status'] for x in rows)),same_cut_sequences=sum(q['same'] for q in seq),cut_sequences_compared=len(seq),methods=[q for q in sums if q['stratum']=='ALL'],pairs=[q for q in pairs if q['stratum']=='ALL'])
 (o/'summary.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k not in ('methods','pairs')},indent=2))
if __name__=='__main__':main()
