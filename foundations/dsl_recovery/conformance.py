"""One-step native conformance audit, one canonical representative per explicit
abstract state. Separate from reachable-path replay. Fixtures are test states,
not claims that all native histories were exhaustively explored.
"""
import shutil
from pathlib import Path
from dsl import need,rule_program,digest,write_json

def audit_representatives(base,M,states,root):
    root=Path(root);root.mkdir();idx={s:i for i,s in enumerate(states)};edges=0;rows=0;rejects=0
    for sid,s in enumerate(states):
        fixture=base.clone(root/'fixture');fixture.log=[]
        if s is None:fixture.failed=True
        else:
            env,k,ph,j,r,q,av,b,v,e,z,d=s
            fixture.env=env;fixture.k=k;fixture.ph=ph;fixture.j=j;fixture.b=b;fixture.v=v;fixture.e=e;fixture.z=z;fixture.d=d
            # Materialise canonical representative, with actual active binaries.
            rp=rule_program(r,fixture.sp.capacity);fixture.version['R']=digest(rp);write_json(fixture.recipes/(fixture.version['R']+'.json'),rp);fixture.native.build(rp,fixture.active)
            for f in fixture.evidence.glob('*.json'):f.unlink()
            for i in range(fixture.sp.n):
                if q&(1<<i):fixture.issue(i)
            for name,bit in [('G',1),('P',2)]:
                if not av&bit:fixture.native.remove(fixture.active,name)
            for f in fixture.support.glob('*.json'):f.unlink()
            if ph:write_json(fixture.support/(str(j)+'.json'),{'demand':j})
        need(fixture.snapshot()==s and fixture.observation()==M.obs[sid] and fixture.terminal()==M.goal[sid],'fixture correspondence')
        for a,action in enumerate(M.actions):
            reached=set()
            for choice in fixture.choices(action):
                child=fixture.clone(root/'child');child.action(action,choice);ns=idx[child.snapshot()]
                need(child.observation()==M.obs[ns] and child.terminal()==M.goal[ns],'native successor semantics')
                reached.add(ns);edges+=1;rejects+=int(s is not None and child.failed)
                shutil.rmtree(child.root)
            need(reached==set(M.trans[sid][a]),f'conformance mismatch {sid} {action}');rows+=1
        shutil.rmtree(fixture.root)
    shutil.rmtree(root)
    return {'states':len(states),'state_action_rows':rows,'executed_successor_choices':edges,'rejecting_successor_choices':rejects,'scope':'one canonical file-backed representative per abstract state; all declared actions and environment choices'}
