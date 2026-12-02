from pathlib import Path
import hashlib
root=Path(__file__).parent
n=0
for line in (root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
    sha,rel=line.split(maxsplit=1);p=root/rel.strip()
    if hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise ValueError(f'mismatch {rel}')
    n+=1
print('MANIFEST PASS',n)
