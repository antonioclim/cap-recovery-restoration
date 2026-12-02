"""Independent certificate checker. Intentionally imports no EPCA solver.
Trusts the supplied finite model, its semantics, and this checker, not a generator.
Run without python -O: assertions enforce the checks; CLI explicitly rejects -O.
"""
import hashlib,json


def digest(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()


def check_model(m):
    if not __debug__: raise RuntimeError('do not run with -O')
    assert type(m['horizon']) is int and m['horizon']>=0
    assert len(m['labels'])==len(m['initial']) and len(set(m['labels']))==len(m['labels'])
    n=len(m['obs']); assert n>0 and all(isinstance(o,str) for o in m['obs'])
    assert len(m['trans'])==len(m['goal'])==n and all(type(g) is bool for g in m['goal'])
    a=len(m['actions']); assert a>0 and len(set(m['actions']))==a
    assert all(type(s) is int and 0<=s<n for s in m['initial'])
    for i,ts in enumerate(m['trans']):
        assert len(ts)==a and all(type(t) is int and 0<=t<n for t in ts)
        if m['goal'][i]: assert all(t==i for t in ts)


def partition(m, states):
    result={}
    for i,s in states.items():
        result.setdefault(m['obs'][s],{})[i]=s
    return result


def check(m,c,mask=None,expected=None):
    check_model(m)
    assert c['model_sha256']==digest(m)
    assert type(c['mask']) is int and 0<=c['mask']<1<<len(m['labels'])
    assert type(c['yes']) is bool
    if mask is not None: assert mask==c['mask']
    if expected is not None: assert c['yes'] is expected
    nodes=c['nodes']; used={}
    def check_node(states,depth,ref,truth):
        assert states and ref in nodes
        context=(tuple(sorted(states.items())),depth,truth)
        if ref in used:
            assert used[ref]==context
            return
        used[ref]=context; p=nodes[ref]
        if depth==0:
            if truth:
                assert p['kind']=='yes_leaf' and all(m['goal'][s] for s in states.values())
            else:
                assert p['kind']=='no_leaf' and type(p['scenario']) is int
                assert p['scenario'] in states and not m['goal'][states[p['scenario']]]
            return
        if truth:
            assert p['kind']=='yes' and type(p['action']) is int and 0<=p['action']<len(m['actions'])
            children=partition(m,{i:m['trans'][s][p['action']] for i,s in states.items()})
            assert set(children)==set(p['branches'])
            for o,st in children.items(): check_node(st,depth-1,p['branches'][o],True)
        else:
            assert p['kind']=='no' and set(p['actions'])=={str(a) for a in range(len(m['actions']))}
            for a in range(len(m['actions'])):
                children=partition(m,{i:m['trans'][s][a] for i,s in states.items()})
                bad=p['actions'][str(a)]; assert bad['obs'] in children
                check_node(children[bad['obs']],depth-1,bad['proof'],False)
    init=partition(m,{i:s for i,s in enumerate(m['initial']) if c['mask']>>i&1})
    if c['yes']:
        assert set(init)==set(c['root'])
        for o,st in init.items(): check_node(st,m['horizon'],c['root'][o],True)
    else:
        o=c['root']['obs']; assert o in init
        check_node(init[o],m['horizon'],c['root']['proof'],False)
    assert set(used)==set(nodes)
    return True


def check_preservation(before,after,c):
    check_model(before); check_model(after)
    assert before['labels']==after['labels'] and before['horizon']==after['horizon']
    assert c['before_sha256']==digest(before) and c['after_sha256']==digest(after)
    assert type(c['preserves']) is bool
    U=1<<len(before['labels'])
    if c['preserves']:
        maxima=c['upper_maxima']; assert all(type(x) is int and 0<=x<U for x in maxima)
        exclusions=c['before_exclusions']; witnesses=c['after_witnesses']
        assert sorted(p['mask'] for p in witnesses)==sorted(maxima)
        for p in exclusions: check(before,p,expected=False)
        for p in witnesses: check(after,p,expected=True)
        # Prove upper coverage WITHOUT trusting completeness of the solver's maxima.
        for x in range(U):
            assert any(x&y==x for y in maxima) or any(x&p['mask']==p['mask'] for p in exclusions)
    else:
        x=c['loss']; assert type(x) is int and 0<x<U
        check(before,c['before_witness'],x,True); check(after,c['after_refutation'],x,False)
        subs=c['after_immediate_subsets']
        assert sorted(p['mask'] for p in subs)==sorted(x^(1<<i) for i in range(x.bit_length()) if x>>i&1)
        for p in subs: check(after,p,expected=True)
    return True
