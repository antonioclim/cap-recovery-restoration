"""Standalone proof checker; no solver imports and no assert-based admission.
Expected model hash/contract/mask/truth MUST be supplied by the caller's trusted
contract registry. This does not authenticate or prove fidelity of that registry.
"""
import hashlib,json

def fail_if(not_ok,message):
    if not_ok:raise ValueError(message)
def need(ok,msg='invalid certificate'):fail_if(not ok,msg)
def hash_model(m):return hashlib.sha256(json.dumps(m,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
def validate(m):
    n=len(m['obs']);a=len(m['actions']);L=len(m['labels'])
    need(type(m['horizon']) is int and m['horizon']>=0 and n>0 and a>0)
    need(type(m['contract']) is str and bool(m['contract']))
    need(all(type(v) is str for field in ('obs','labels','actions') for v in m[field]))
    need(len(set(m['labels']))==L and len(set(m['actions']))==a and len(m['initial'])==L)
    need(len(m['goal'])==len(m['trans'])==n and all(type(g) is bool for g in m['goal']))
    def valid(ss):return bool(ss) and list(ss)==sorted(set(ss)) and all(type(s) is int and 0<=s<n for s in ss)
    need(all(valid(ss) for ss in m['initial']))
    need(all(len(row)==a and all(valid(ts) for ts in row) for row in m['trans']))

def check(m,c,*,expected_hash,contract,mask,truth):
    validate(m)
    need(type(mask) is int and 0<=mask<1<<len(m['labels']) and type(truth) is bool)
    need(hash_model(m)==expected_hash==c['model_sha256'] and m['contract']==contract==c['contract'],'trusted binding mismatch')
    need(type(c['mask']) is int and c['mask']==mask and c['yes'] is truth)
    nodes=c['nodes']; used={}
    def split(Q):
        result={}
        for j,s in Q:result.setdefault(m['obs'][s],set()).add((j,s))
        return {o:tuple(sorted(v)) for o,v in result.items()}
    def advance(Q,a):return split({(j,t) for j,s in Q for t in m['trans'][s][a]})
    def walk(Q,h,ref,yes):
        need(Q and type(ref) is str and ref in nodes)
        key=(Q,h,yes)
        if ref in used:need(used[ref]==key,'inconsistent DAG context');return
        used[ref]=key;p=nodes[ref]
        need(p['yes'] is yes and type(p['h']) is int and p['h']==h)
        need(all(len(x)==2 and all(type(v) is int for v in x) for x in p['belief']))
        need(tuple(tuple(x) for x in p['belief'])==Q)
        if h==0:
            need(p['kind']=='leaf')
            if yes:need(all(m['goal'][s] for j,s in Q))
            else:
                bad=tuple(p['bad']);need(len(bad)==2 and all(type(x) is int for x in bad) and bad in Q and not m['goal'][bad[1]])
        elif yes:
            a=p['action'];need(p['kind']=='act' and type(a) is int and 0<=a<len(m['actions']))
            B=advance(Q,a);need(set(B)==set(p['branches']),'missing adversarial branch')
            for o,q in B.items():walk(q,h-1,p['branches'][o],True)
        else:
            need(p['kind']=='act' and set(p['actions'])=={str(a) for a in range(len(m['actions']))},'missing controller action')
            for a in range(len(m['actions'])):
                d=p['actions'][str(a)]; B=advance(Q,a);need(d['obs'] in B)
                walk(B[d['obs']],h-1,d['proof'],False)
    B=split((j,s) for j,ss in enumerate(m['initial']) if mask>>j&1 for s in ss)
    if truth:
        need(set(B)==set(c['root']))
        for o,q in B.items():walk(q,m['horizon'],c['root'][o],True)
    else:
        o=c['root']['obs'];need(o in B);walk(B[o],m['horizon'],c['root']['proof'],False)
    need(set(nodes)==set(used),'extraneous proof nodes')
    return True

def check_preservation(before,after,bundle,*,before_hash,after_hash,contract,expected):
    validate(before);validate(after)
    need(type(expected) is bool and bundle['preserves'] is expected)
    need(before['labels']==after['labels'] and before['horizon']==after['horizon'] and before['contract']==after['contract']==contract)
    need(hash_model(before)==before_hash and hash_model(after)==after_hash)
    need(bundle['before_sha256']==before_hash and bundle['after_sha256']==after_hash and bundle['contract']==contract)
    def chk(m,p,msk,t,h):return check(m,p,expected_hash=h,contract=contract,mask=msk,truth=t)
    U=1<<len(before['labels'])
    if expected:
        up=bundle['upper'];neg=bundle['exclusions'];pos=bundle['witnesses']
        need(all(type(x) is int and 0<=x<U for x in up))
        need(sorted(p['mask'] for p in pos)==sorted(up))
        for p in neg:chk(before,p,p['mask'],False,before_hash)
        for p in pos:chk(after,p,p['mask'],True,after_hash)
        for C in range(U):need(any(C&x==C for x in up) or any(C&p['mask']==p['mask'] for p in neg),'incomplete upper cover')
    else:
        C=bundle['loss'];need(type(C) is int and 0<C<U)
        chk(before,bundle['old'],C,True,before_hash);chk(after,bundle['new'],C,False,after_hash)
        sub=bundle['subsets'];need(sorted(p['mask'] for p in sub)==sorted(C^(1<<j) for j in range(C.bit_length()) if C>>j&1))
        for p in sub:chk(after,p,p['mask'],True,after_hash)
    return True
