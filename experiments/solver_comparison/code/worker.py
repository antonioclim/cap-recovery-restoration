"""One method/case in fresh process, 3 repeated in-process trials."""
import argparse,gc,json,resource,traceback
from pathlib import Path
from time import perf_counter
import producer as p, checker as c
from compare import boundary,cap,direct,cost_cover,Disagreement
import cover_checker as cc
LIMIT=5_000_000; CHECK=20_000_000

def compact(q):return json.dumps(q,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')

def run(i,method,rep,out):
 m=p.Meter(LIMIT);row=dict(name=i['name'],method=method,rep=rep,status='UNKNOWN',cost=None,mask=None)
 t=perf_counter();phase='boundary';cert=None;direct_result=None
 try:
  t0=perf_counter();old,A=boundary(i,m);row.update(boundary_s=perf_counter()-t0,boundary_bytes=len(compact(old)),attainable_unions=A,old_maxima=len(old['positive']),boundary_work=m.n)
  phase='boundary_verify';t0=perf_counter();mo,_,cat,_,_=c.parse_instance(i);work=c.Work(CHECK);P,_,_=c.check_old(mo,cat,old,work);row.update(boundary_verify_s=perf_counter()-t0,boundary_verify_work=work.used)
  if sorted(P)!=[v[0] for v in old['positive']]:raise Disagreement('boundary mismatch')
  phase='produce';t0=perf_counter()
  if method in ('D','H'):
   t1=perf_counter();direct_result,meta=direct(i,sorted(P));row.update(meta,direct_s=perf_counter()-t1,direct_status=direct_result['status'],direct_cost=direct_result['cost'])
  if method=='D':
   row.update(status=direct_result['status'],cost=direct_result['cost'],mask=direct_result['mask'],witness_bytes=len(compact(direct_result)),produce_s=perf_counter()-t0)
  else:
   if method in ('U','S','T','N'):cert,met=cap(i,old,m,method)
   else:cert,met=cost_cover(i,old,m,method,direct_result)
   row.update(met,produce_s=perf_counter()-t0,producer_status=cert['status'],producer_cost=cert['cost'])
   phase='serialize_parse';t0=perf_counter();raw=compact(cert)
   if len(raw)>c.MAX_BYTES:raise p.Limit('certificate bytes')
   q=json.loads(raw);row.update(cert_bytes=len(raw),serialize_parse_s=perf_counter()-t0)
   phase='proof_verify';t0=perf_counter();ver=(c.outcome if method in ('U','S','T','N') else cc.outcome)(i,q,CHECK);row.update(proof_verify_s=perf_counter()-t0,checker=ver,status=ver['status'],cost=ver.get('cost'),mask=cert['mask'])
   if not ver['status'].startswith('VERIFIED_'):row['reason']=ver.get('reason')
   if rep==0:(out/'certificate.json').write_bytes(raw+b'\n')
 except (p.Limit,c.Limit,MemoryError,RecursionError) as e:row.update(status='UNKNOWN',reason=f'{phase}: {type(e).__name__}: {e}')
 except Exception as e:row.update(status='ERROR',reason=f'{phase}: {type(e).__name__}: {e}',traceback=traceback.format_exc())
 row.update(total_s=perf_counter()-t,work_units=m.n,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
 if direct_result is not None and rep==0:(out/'direct_result.json').write_bytes(compact(direct_result)+b'\n')
 return row

if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('casefile');a.add_argument('case',type=int);a.add_argument('method');a.add_argument('out');a.add_argument('--reps',type=int,default=3);args=a.parse_args();out=Path(args.out);out.mkdir(parents=True,exist_ok=True);data=json.loads(Path(args.casefile).read_text());i=data[args.case]['instance']
 for rep in range(args.reps):
  gc.collect();r=run(i,args.method,rep,out);r['stratum']=data[args.case]['stratum'];print(json.dumps(r,sort_keys=True),flush=True)
