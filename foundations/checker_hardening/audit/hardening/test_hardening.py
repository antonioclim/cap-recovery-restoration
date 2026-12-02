"""Execute on a private copy of Phase 5B; no mutation of canonical inputs."""
import sys, tempfile, shutil, subprocess, json, os
from pathlib import Path
source=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
probe=r'''
import json,tempfile,pathlib
import checker, ledger_domain as l, boundary_pcec as bp
D=l.read_design();v=D['variants'][0];a=l.arch(v,D);ct=D['contract'];bad=dict(ct,contexts=[1,2]);results={}
for name,c in [('canonical',ct),('wrong_contract',bad)]:
 with tempfile.TemporaryDirectory() as t:
  try:
   p=bp.make_packet(a,a,c);l.activate_ledger(t,'base',v,c,a,a,p);results[name]='accepted'
  except (RuntimeError, ValueError):results[name]='rejected'
  if results[name]=='rejected' and pathlib.Path(t,'CURRENT').exists():raise RuntimeError('failed admission changed CURRENT')
with tempfile.TemporaryDirectory() as t:
 work=pathlib.Path(t)/'fixture';work.mkdir()
 try:
  l.activate_ledger(work,'../outside',v,ct,a,a,bp.make_packet(a,a,ct));results['path_component']='accepted'
 except (RuntimeError, ValueError):results['path_component']='rejected'
 if results['path_component']=='rejected' and ((work/'CURRENT').exists() or (work.parent/'outside').exists()):raise RuntimeError('invalid name escaped the private fixture')
# The old proof returns False (a negative conclusion), but accepts a noncanonical bool layer.
b={'d':1,'rules':[[0,0,0]],'cap':1,'budget':[0,0],'obs':[0]}
for name,initial in [('integer_layer',[0,0,0,0]),('bool_layer',[False]*4),('float_layer',[0.0]*4)]:
 try:
  r=checker.verify(b,1,{'kind':'no','layers':[[initial],[[0,0,0,0]]]});results[name]='accepted_negative' if r is False else 'unexpected_positive'
 except ValueError:results[name]='rejected'
print(json.dumps(results,sort_keys=True))
'''
res={};env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
with tempfile.TemporaryDirectory(prefix='cap6a-hardening-') as td:
 p=Path(td)/'5B';shutil.copytree(source,p,ignore=shutil.ignore_patterns('__pycache__'))
 for mode in ('original','hardened'):
  if mode=='hardened':
   for name in ('checker.py','ledger_domain.py'):shutil.copy2(Path(__file__).parent/name,p/name)
  for opt in ([],['-O']):
   key=mode+('_O' if opt else '')
   res[key]=json.loads(subprocess.check_output([sys.executable,*opt,'-c',probe],cwd=p,env=env,text=True))
   expected={'canonical':'accepted','wrong_contract':'accepted' if mode=='original' else 'rejected','path_component':'accepted' if mode=='original' else 'rejected','integer_layer':'accepted_negative','bool_layer':'accepted_negative' if mode=='original' else 'rejected','float_layer':'accepted_negative' if mode=='original' else 'rejected'}
   if res[key]!=expected:raise RuntimeError((key,res[key],expected))
 for opt in ([],['-O']):
  log=subprocess.check_output([sys.executable,*opt,'verify_results.py'],cwd=p,env=env,text=True,stderr=subprocess.STDOUT)
  (out/('hardened_verify_O.log' if opt else 'hardened_verify.log')).write_text(log)
  res['hardened_canonical'+('_O' if opt else '')]='PASS'
(out/'hardening_results.json').write_text(json.dumps(res,indent=2,sort_keys=True)+'\n');print(json.dumps(res,indent=2))
