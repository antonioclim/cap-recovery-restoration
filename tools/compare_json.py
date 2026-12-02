import json,sys
from pathlib import Path
a,b=(json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:])
if a!=b: raise SystemExit("FAIL: JSON values differ")
print("PASS: equal JSON values")
