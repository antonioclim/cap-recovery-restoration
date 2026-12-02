"""Independent certificate checker. Does not call model.solve or its coverage routine."""
import json,hashlib

def req(ok,msg='certificate rejected'):
    if not ok:raise ValueError(msg)
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
def verify(a,u,p):
    # validation independently uses explicit type/range tests; labels are trusted contract data
    req(type(a) is dict and set(a)=={'d','rules','cap','budget','obs'});d=a['d'];req(type(d) is int and 1<=d<=16 and type(u) is int and 0<=u<2**d)
    r=a['rules'];c=a['cap'];B,V=a['budget'];obs=a['obs'];req(type(r) is list and len(r)<=64 and type(c) is int and 0<=c<=len(r) and len(obs)==d and all(type(o) is int and 0<=o<d for o in obs));req(all(type(v) is int and 0<=v<=10000 for v in (B,V)))
    req(all(type(t) is list and len(t)==3 and all(type(v) is int for v in t) and 0<=t[0]<2**d and 0<=t[1]<=10000 and 0<=t[2]<=10000 for t in r))
    req(type(p) is dict and p.get('kind') in ('yes','no'))
    groups=[{j for j in range(d) if u&(1<<j) and obs[j]==o} for o in sorted(set(obs))];groups=[g for g in groups if g]
    covers=[{j for j in range(d) if mask&(1<<j)} for mask,_,_ in r]
    if p['kind']=='yes':
        req(set(p)=={'kind','selected'});s=p['selected'];req(type(s) is list and len(s)<=c and all(type(i) is int and 0<=i<len(r) for i in s) and len(set(s))==len(s));req(sum(r[i][1] for i in s)<=B and sum(r[i][2] for i in s)<=V)
        req(all(any(g<=covers[i] for i in s) for g in groups));return True
    req(set(p)=={'kind','layers'} and u!=0);layers=p['layers'];req(len(layers)==len(r)+1)
    req(type(layers) is list and type(layers[0]) is list and len(layers[0])==1 and type(layers[0][0]) is list and len(layers[0][0])==4 and all(type(z) is int for z in layers[0][0]) and layers[0]==[[0,0,0,0]],'noncanonical initial layer')
    prev={(0,0,0,0)};goal=2**len(groups)-1
    for i,t in enumerate(r):
        m=sum(2**j for j,g in enumerate(groups) if g<=covers[i]);nxt=set(prev)
        if m:
            for x,k,b,v in prev:
                if k+1<=c and b+t[1]<=B and v+t[2]<=V:nxt.add((x|m,k+1,b+t[1],v+t[2]))
        layer=layers[i+1];req(type(layer) is list and all(type(row) is list and len(row)==4 and all(type(z) is int for z in row) for row in layer));req(len(layer)==len(nxt) and set(map(tuple,layer))==nxt,'incomplete or incorrect negative layer');prev=nxt
    req(all(x!=goal for x,*_ in prev),'feasible goal in negative proof');return False

def verify_bundle(bundle,contract,old,new):
    req(bundle['contract_sha']==digest(contract) and bundle['old_sha']==digest(old) and bundle['new_sha']==digest(new),'binding mismatch')
    req(old['d']==new['d']==contract['d'] and old['budget']==new['budget']==contract['budget'])
    env=contract['contexts'];ids=bundle['contexts'];req(type(ids) is list and all(type(i) is int and 0<=i<len(env) for i in ids) and len(set(ids))==len(ids));u=0
    for i in ids:u|=env[i]
    req(u==bundle['union']);req(verify(old,u,bundle['old_proof']) is True);req(verify(new,u,bundle['new_proof']) is False)
    req(len(bundle['minimal'])==len(ids))
    for i,p in zip(ids,bundle['minimal']):
        w=0
        for j in ids:
            if j!=i:w|=env[j]
        req(verify(new,w,p) is True)
    return True
