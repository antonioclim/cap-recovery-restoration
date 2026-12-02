"""Check and expose the adversarial model modules in the distributed tree."""
import sys,hashlib
from pathlib import Path
from dsl import need
ROOT=Path(__file__).resolve().parent
TARGET=ROOT.parent/'adversarial_recovery'
def load():
    seen=set()
    for line in (TARGET/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        h,p=line.split('  ',1); f=(TARGET/p).resolve()
        need(p not in seen and f.is_relative_to(TARGET.resolve()) and f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest()==h,'upstream mismatch '+p)
        seen.add(p)
    if str(TARGET) not in sys.path:sys.path.insert(0,str(TARGET))
    return len(seen)
