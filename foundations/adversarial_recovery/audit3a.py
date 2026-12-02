"""Reproduce a concrete admission-script failure under -O in a disposable copy.
Do not change canonical upstream. Also rerun original test suite normally.
"""
import tempfile,shutil,subprocess,sys,json,hashlib
from pathlib import Path
from restore_upstream import restore,verify
ROOT=Path(__file__).parent
root,n=restore()
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'copy';shutil.copytree(root,p)
    normal=subprocess.run([sys.executable,'run_tests.py'],cwd=p,text=True,capture_output=True,check=True)
    if verify(p)!=n:raise ValueError('upstream output changed')
    clean=subprocess.run([sys.executable,'verify_artifacts.py'],cwd=p,text=True,capture_output=True,check=True)
    f=p/'loss_certificate.json';c=json.loads(f.read_text());c['before_sha256']='0'*64;f.write_text(json.dumps(c))
    damaged=subprocess.run([sys.executable,'verify_artifacts.py'],cwd=p,text=True,capture_output=True)
    optimised=subprocess.run([sys.executable,'-O','verify_artifacts.py'],cwd=p,text=True,capture_output=True)
    if not (damaged.returncode!=0 and optimised.returncode==0 and 'loss_certificate.json PASS' in optimised.stdout):raise ValueError('expected optimized-mode flaw not reproduced')
    result={'upstream_manifest_files':n,'normal_suite_pass':True,'normal_clean_certificates_pass':True,'normal_tampered_exit':damaged.returncode,'optimized_tampered_exit':optimised.returncode,'optimized_false_pass':optimised.stdout.splitlines(),'normal_suite_stdout':normal.stdout.splitlines(),'upstream_manifest_sha256':hashlib.sha256((root/'SHA256SUMS.txt').read_bytes()).hexdigest()}
(ROOT/'audit3a_results.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print('AUDIT PASS; confirmed 3A optimized CLI false PASS')
