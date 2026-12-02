"""Verify shipped proof artefacts without re-running proposal/search algorithms."""
import json
from pathlib import Path
from checker import check_preservation
from repair_checker import check_replacement
root=Path(__file__).parent
load=lambda name:json.loads((root/name).read_text(encoding='utf-8'))
b=load('insurance_before.json');a=load('insurance_after.json')
for m0,m1,name in [(b,a,'loss_certificate.json'),(a,b,'preservation_certificate.json'),(a,b,'transported_preservation_certificate.json')]:
    assert check_preservation(m0,m1,load(name));print(name, 'PASS')
r=load('local_replacement_example.json');assert check_replacement(r['n'],r['old'],r['new'],r['protected'],r['certificate']);print('local_replacement_example.json PASS')
