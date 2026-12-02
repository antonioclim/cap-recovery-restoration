"""Verify a directory's SHA-256 manifest; fail closed including with Python -O."""
from pathlib import Path
import hashlib,sys,re

def require(c,msg):
    if not c:raise RuntimeError(msg)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root,strict=False):
    root=Path(root).resolve();rows={}
    for line in (root/'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        h,name=line.split(None,1);name=name.lstrip('*');p=Path(name)
        require(re.fullmatch('[0-9a-f]{64}',h) is not None,'bad digest')
        require(not p.is_absolute() and '..' not in p.parts and '\\' not in name and not ':' in name,'unsafe path')
        name=p.as_posix();require(name not in rows,'duplicate manifest row')
        q=root/p;require(q.resolve().is_relative_to(root) and q.is_file() and not q.is_symlink(),'bad file '+name)
        require(digest(q)==h,'checksum mismatch '+name);rows[name]=h
    if strict:
        files={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}-{'SHA256SUMS.txt'}
        require(files==set(rows),'unmanifested/missing file: '+str(files.symmetric_difference(rows)))
    return len(rows)
if __name__=='__main__':print('PASS',verify(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent,strict=True),'entries')
