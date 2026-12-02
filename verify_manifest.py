"""Verify every listed file and reject missing/unlisted files; no assertions."""
import hashlib,sys
from pathlib import Path
root=Path(__file__).resolve().parent
seen=set()
for line in (root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
    h,n=line.split('  ',1);p=(root/n).resolve()
    if n in seen or not p.is_relative_to(root) or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise SystemExit('FAIL '+n)
    seen.add(n)
actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p!=root/'SHA256SUMS.txt' and '.git' not in p.parts}
if actual!=seen:raise SystemExit('Unexpected/missing files: '+str(sorted(actual^seen)))
print('PASS',len(seen),'manifest entries')
