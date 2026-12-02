"""Check shipped models and proofs without running the search algorithms.
The shipped registry is a demonstration of independently supplied bindings;
it must be independently authenticated in a real deployment.
"""
import json
from pathlib import Path
from checker3b import check,check_preservation,need
from insurance3b import Spec,audit_model
from game import Game
ROOT=Path(__file__).parent
load=lambda name:json.loads((ROOT/name).read_text(encoding='utf-8'))
reg=load('trusted_registry.json');m={}
for role in ('before','after'):
    m[role]=load(f'insurance_{role}.json');g=Game.load(m[role]);r=reg[role]
    need(g.digest()==r['sha256'] and g.contract==r['contract'])
    z=load(f'insurance_{role}_semantics.json');sp=z['spec'];sp['envelopes']=tuple(sp['envelopes']);states=[tuple(s) if s is not None else None for s in z['states']]
    n=audit_model(Spec(**sp),g,states);print(role,'semantic audit PASS',n)
for name,a,b,t in [('preservation','before','after',True),('loss','after','before',False)]:
    need(check_preservation(m[a],m[b],load(name+'_bundle.json'),before_hash=reg[a]['sha256'],after_hash=reg[b]['sha256'],contract=reg[a]['contract'],expected=t));print(name,'PASS')
r=reg['counterexample'];need(check(load('counterexample_model.json'),load('counterexample_refutation.json'),expected_hash=r['sha256'],contract=r['contract'],mask=r['mask'],truth=r['truth']));print('counterexample PASS')
