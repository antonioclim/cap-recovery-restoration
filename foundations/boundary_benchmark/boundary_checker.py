"""Independent attainable-boundary verifier; does not import search module."""
from checker import verify, digest, req

def attainable(contract):
    req(type(contract) is dict and set(contract)=={'d','budget','contexts','width'},'contract fields')
    d=contract['d'];req(type(d) is int and 1<=d<=16 and type(contract['contexts']) is list)
    req(type(contract['budget']) is list and len(contract['budget'])==2 and all(type(v) is int and 0<=v<=10000 for v in contract['budget']))
    req(type(contract['width']) is int and 3<=contract['width']<=8)
    e=contract['contexts'];req(all(type(i) is int and 0<i<2**d for i in e),'invalid envelope')
    s={frozenset()}
    for mask in e:
        t=frozenset(i for i in range(d) if mask & 2**i);s |= {u | t for u in s}
    return {sum(2**i for i in u) for u in s}

def bindings(a,b,contract,packet):
    req(a['d']==b['d']==contract['d'] and a['budget']==b['budget']==contract['budget'],'contract/model mismatch')
    req(packet['contract_sha']==digest(contract) and packet['old_sha']==digest(a) and packet['new_sha']==digest(b),'certificate binding')

def _rows(rows,allowed):
    req(type(rows) is list)
    out={}
    for row in rows:
        req(type(row) is dict and set(row)=={'u','proof'} and type(row['u']) is int and row['u'] in allowed and row['u'] not in out,'bad/duplicate row')
        out[row['u']]=row['proof']
    return out

def _is_antichain(values):return all(not (a!=b and a&b==a) for a in values for b in values)
def verify_old(a,contract,cert):
    A=attainable(contract)
    req(set(cert)=={'model_sha','contract_sha','positive','negative'} and cert['model_sha']==digest(a) and cert['contract_sha']==digest(contract),'old frontier binding')
    req(a['d']==contract['d'] and a['budget']==contract['budget'])
    p=_rows(cert['positive'],A); n=_rows(cert['negative'],A)
    req(p and _is_antichain(p) and _is_antichain(n),'boundary is not antichain')
    for u,x in p.items():req(verify(a,u,x) is True,'positive boundary witness')
    for u,x in n.items():req(verify(a,u,x) is False,'negative boundary witness')
    for u in A:
        pos=any(u&v==u for v in p);neg=any(u&v==v for v in n)
        req(pos != neg,'incomplete or overlapping old boundary')
    return set(p)

def check(a,b,contract,packet):
    req(type(packet) is dict and packet.get('scheme') in ('full','boundary'))
    req(set(packet)=={'scheme','contract_sha','old_sha','new_sha','old','new'})
    bindings(a,b,contract,packet);A=attainable(contract)
    if packet['scheme']=='boundary':positive=verify_old(a,contract,packet['old'])
    else:
        old=_rows(packet['old'],A);req(set(old)==A,'incomplete old classification')
        positive={u for u,x in old.items() if verify(a,u,x)}
    new=_rows(packet['new'],positive);req(set(new)==positive,'incomplete new obligations')
    unknown=loss=False
    for u,x in new.items():
        if x is None:unknown=True
        elif not verify(b,u,x):loss=True
    return 'LOSS' if loss else 'UNKNOWN' if unknown else 'PRESERVED'
