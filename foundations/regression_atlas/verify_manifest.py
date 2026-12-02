import hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
rows=(root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines();seen=set()
for row in rows:
    sha,name=row.split('  ',1);p=(root/name).resolve()
    if not p.is_relative_to(root) or name in seen or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise SystemExit('MANIFEST FAIL '+name)
    seen.add(name)
print('MANIFEST PASS',len(seen))
