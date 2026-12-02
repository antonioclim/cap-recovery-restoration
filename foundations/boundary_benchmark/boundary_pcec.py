"""Boundary certificate production and guarded adapter to canonical 4B PCEC."""
import model, native, boundary_checker as bc
from pathlib import Path

def attain(contract):return {u for u,h in enumerate(model.union_hist(contract['contexts'],contract['d'])) if h}
def rows(proofs):return [{'u':u,'proof':proofs[u]} for u in sorted(proofs)]
def make_old(a,contract,decide):
    A=attain(contract);todo=set(A);p={};n={};turn=0
    while todo:
        u=(max if turn%2==0 else min)(todo,key=lambda x:(x.bit_count(),x));turn+=1
        status,proof=decide(a,u);model.need(status is not None,'old classification incomplete')
        if status:p[u]=proof;todo={x for x in todo if x&u!=x}
        else:n[u]=proof;todo={x for x in todo if x&u!=u}
    P={u:x for u,x in p.items() if not any(u!=v and u&v==u for v in p)}
    N={u:x for u,x in n.items() if not any(u!=v and u&v==v for v in n)}
    return {'model_sha':model.sha(a),'contract_sha':model.sha(contract),'positive':rows(P),'negative':rows(N)}
def exact(a,u):
    s,p,_=model.solve(a,u,proof=True);return s,p

def make_packet(a,b,contract,old_decide=exact,new_decide=exact,scheme='boundary',old_boundary=None):
    A=attain(contract)
    if scheme=='boundary':
        old=old_boundary if old_boundary is not None else make_old(a,contract,old_decide)
        pos={r['u'] for r in old['positive']}
    else:
        old=[];pos=set()
        for u in sorted(A):
            s,p=old_decide(a,u);model.need(s is not None,'old classification incomplete');old.append({'u':u,'proof':p})
            if s:pos.add(u)
    new=[]
    for u in sorted(pos):
        s,p=new_decide(b,u);new.append({'u':u,'proof':p})
    return {'scheme':scheme,'old_sha':model.sha(a),'new_sha':model.sha(b),'contract_sha':model.sha(contract),'old':old,'new':new}

def activate(root,stage,proof,contract,old,new):
    """Independent boundary proof then trusted native staging/active binding checks.
    No untrusted concurrent filesystem writers; canonical native.activate checks semantics,
    CURRENT and budget/width/contract; functional branch invoked only after preservation.
    Bootstrap must use old == new and canonical full EPCA admission.
    """
    model.need(proof['scheme']=='boundary','boundary required');model.need(bc.check(old,new,contract,proof)=='PRESERVED','boundary rejection or unknown')
    if not (Path(root)/'CURRENT').exists():
        model.need(old==new,'wrong bootstrap');packet=make_packet(old,new,contract,scheme='full');n={r['u']:r['proof'] for r in packet['new']}
        legacy={'contract_sha':model.sha(contract),'old_sha':model.sha(old),'new_sha':model.sha(new),'rows':[{'u':r['u'],'old':r['proof'],'new':n.get(r['u'])} for r in packet['old']]}
        native.activate(root,stage,legacy,contract,old,new,'epca')
    else:native.activate(root,stage,None,contract,old,new,'functional')
