"""Compare deterministic output trees. Timing is excluded; binary digests and
sizes and compiler/platform provenance are normalised ONLY if --portable is given.
Default mode requires byte-for-byte identical deterministic artifacts.
"""
import argparse,csv,json
from pathlib import Path
from dsl import need

def main(a,b,portable):
    def files(p):return {x.relative_to(p).as_posix():x for x in p.rglob('*') if x.is_file() and x.name!='timing.csv'}
    x,y=files(a),files(b);need(set(x)==set(y),'different output inventory')
    # Cross-toolchain reproducibility cannot demand identical executable hashes.
    skip={'compiler','platform','python','binary_sha256','binary_bytes','record_sha256'}
    def norm(o):
        if isinstance(o,dict):return {k:norm(v) for k,v in o.items() if k not in skip}
        if isinstance(o,list):return [norm(v) for v in o]
        return o
    mismatch=[]
    for k in sorted(x):
        if x[k].read_bytes()==y[k].read_bytes():continue
        if portable and k.endswith('.json') and norm(json.loads(x[k].read_text()))==norm(json.loads(y[k].read_text())):continue
        if portable and k=='candidates.csv':
            def rows(f):
                with f.open(newline='',encoding='utf-8') as fp:return [{a:b for a,b in r.items() if a!='binary_bytes'} for r in csv.DictReader(fp)]
            if rows(x[k])==rows(y[k]):continue
        mismatch.append(k)
    need(not mismatch,f'deterministic artifacts differ: {mismatch}')
    print('REPRODUCTION PASS',len(x),'files; timing excluded; portable='+str(portable))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('canonical',type=Path);a.add_argument('reproduced',type=Path);a.add_argument('--portable',action='store_true');z=a.parse_args();main(z.canonical,z.reproduced,z.portable)
