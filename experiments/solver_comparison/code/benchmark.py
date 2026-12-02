"""Serial scheduler; preserves all trial rows, logs and process timeouts."""
import argparse,json,os,random,subprocess,sys,time,platform,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
METHODS=['U','S','T','N','D','H','E']

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--reps',type=int,default=3);a=p.parse_args();out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=False)
 data=json.loads((ROOT/'corpus/cases.json').read_text());rng=random.Random(73120261202);env=os.environ.copy();env.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1');aff=None
 if hasattr(os,'sched_getaffinity'):
  aff=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{aff})
 import scipy,numpy
 metadata=dict(python=sys.version,platform=platform.platform(),cpu_affinity=aff,scipy=scipy.__version__,numpy=numpy.__version__,reps=a.reps,timeout_s=45,seed_order=73120261202,threads={k:env[k] for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},corpus_sha256=hashlib.sha256((ROOT/'corpus/cases.json').read_bytes()).hexdigest())
 (out/'environment.json').write_text(json.dumps(metadata,indent=2,sort_keys=True)+'\n')
 with (out/'trials.jsonl').open('w',encoding='utf-8') as f:
  for idx,r in enumerate(data):
   i=r['instance'];methods=METHODS[:-1]+(['E'] if len(i['edits'])<=12 else []);rng.shuffle(methods)
   for method in methods:
    d=out/'objects'/i['name']/method;d.mkdir(parents=True,exist_ok=True);cmd=[sys.executable,'-B',str(ROOT/'code/worker.py'),str(ROOT/'corpus/cases.json'),str(idx),method,str(d),'--reps',str(a.reps)]
    start=time.perf_counter();timeout=False
    try:
     s=subprocess.run(cmd,capture_output=True,timeout=45,env=env);stdout=s.stdout;stderr=s.stderr;code=s.returncode
    except subprocess.TimeoutExpired as e:timeout=True;stdout=e.stdout or b'';stderr=e.stderr or b'';code=None
    elapsed=time.perf_counter()-start
    (d/'stdout.jsonl').write_bytes(stdout);(d/'stderr.log').write_bytes(stderr)
    rows=[]
    for line in stdout.splitlines():
     try:rows.append(json.loads(line))
     except ValueError:pass
    reps={q['rep'] for q in rows}
    for rep in range(a.reps):
     if rep not in reps:rows.append(dict(name=i['name'],stratum=r['stratum'],method=method,rep=rep,status='UNKNOWN' if timeout else 'ERROR',cost=None,reason='process timeout' if timeout else f'process exit {code}'))
    for q in sorted(rows,key=lambda x:x['rep']):
     q.update(process_elapsed_s=elapsed,process_exit=code,process_timeout=timeout,edits=len(i['edits']),faults=i['old']['d']);f.write(json.dumps(q,sort_keys=True)+'\n');f.flush()
   print(idx+1,i['name'],flush=True)
if __name__=='__main__':main()
