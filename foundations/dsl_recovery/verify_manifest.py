from pathlib import Path
import hashlib
ROOT=Path(__file__).resolve().parent
seen=set()
for row in (ROOT/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
    h,name=row.split('  ',1);p=(ROOT/name).resolve()
    if len(h)!=64 or not p.is_relative_to(ROOT) or name in seen or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError(f'manifest mismatch: {name}')
    seen.add(name)
if not seen:raise ValueError('empty manifest')
print('MANIFEST PASS',len(seen))
