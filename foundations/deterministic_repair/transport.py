"""Reuse a checked positive policy proof after an update.
A failed transport is UNKNOWN about preservation, not an impossibility proof.
The optional observation_map is deterministic, public, and maps new obs to old.
"""
from checker import check
from epca import antichain,decision,boundary


def transport(before,after,old_proof,observation_map=None):
    assert before.labels==after.labels and before.horizon==after.horizon
    check(before.data(),old_proof,expected=True)
    mapping=observation_map or {}
    def oldobs(o):return mapping.get(o,o)
    after_idx={name:a for a,name in enumerate(after.actions)}
    nodes={};memo={}
    class Failed(Exception):pass
    def recurse(rows,h,ref):
        key=(rows,h,ref)
        if key in memo:return memo[key]
        if ref not in old_proof['nodes']:raise Failed('missing policy branch')
        p=old_proof['nodes'][ref]
        if h==0:
            if not all(after.goal[s] for i,s in rows):raise Failed('post goal false')
            record={'kind':'yes_leaf'}
        else:
            name=before.actions[p['action']]
            if name not in after_idx:raise Failed('old action unavailable')
            a=after_idx[name];branches={}
            for o,rs in after.split(after.advance(rows,a)):
                op=oldobs(o)
                if op not in p['branches']:raise Failed('new observation outside policy')
                branches[o]=recurse(rs,h-1,p['branches'][op])
            record={'kind':'yes','action':a,'branches':branches}
        i=str(len(nodes));nodes[i]=record;memo[key]=i;return i
    mask=old_proof['mask'];root={}
    try:
        for o,rows in after.split(after.rows(mask)):
            op=oldobs(o)
            if op not in old_proof['root']:raise Failed('new initial observation outside policy')
            root[o]=recurse(rows,after.horizon,old_proof['root'][op])
    except Failed as exc:return {'status':'UNKNOWN','reason':str(exc)}
    p={'model_sha256':after.digest(),'mask':mask,'yes':True,'root':root,'nodes':nodes}
    check(after.data(),p,mask,True)
    return {'status':'PROVED','certificate':p}


def incremental_preservation(before,after,observation_map=None):
    """Use certified baseline maximal sets as obligations; reuse old policy if
    possible, else solve the residual obligation exactly. No false rejection.
    Counts obligations, not wall-clock speedups. Produces independent proofs.
    """
    assert before.labels==after.labels and before.horizon==after.horizon
    a0=antichain(before);witnesses=[];reuse=0;fallback=0
    for x in a0:
        old=decision(before,x); assert old['yes']
        r=transport(before,after,old,observation_map)
        if r['status']=='PROVED':p=r['certificate'];reuse+=1
        else:
            p=decision(after,x);fallback+=1
        if not p['yes']:
            # Exact inclusion-minimal loss; only a proven negative permits deletion.
            for i in range(x.bit_length()):
                if x>>i&1 and not decision(after,x^(1<<i))['yes']:x^=1<<i
            c={'before_sha256':before.digest(),'after_sha256':after.digest(),'preserves':False,'loss':x,
               'before_witness':decision(before,x),'after_refutation':decision(after,x),
               'after_immediate_subsets':[decision(after,x^(1<<i)) for i in range(x.bit_length()) if x>>i&1]}
            return c,{'transported':reuse,'fallback':fallback}
        witnesses.append(p)
    c={'before_sha256':before.digest(),'after_sha256':after.digest(),'preserves':True,'upper_maxima':list(a0),
       'before_exclusions':[decision(before,x) for x in boundary(a0,before.universe)],'after_witnesses':witnesses}
    return c,{'transported':reuse,'fallback':fallback}
