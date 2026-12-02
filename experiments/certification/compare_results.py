"""Compare deterministic small-suite results to canonical outputs."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parent/'results'/'normal'
if len(sys.argv)<2:raise SystemExit('Provide one or more output directories')
for directory in sys.argv[1:]:
    for name in ('cases.csv','certificates.json','summary.json','tamper.csv'):
        a=(root/name).read_bytes().replace(b'\r\n',b'\n');b=(Path(directory)/name).read_bytes().replace(b'\r\n',b'\n')
        if a!=b:raise SystemExit('Mismatch: '+str(Path(directory)/name))
    print('PASS 4/4',directory)
