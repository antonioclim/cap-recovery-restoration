"""Independent 7F finite differential audit. No solver code is imported by the oracle."""
from pathlib import Path
import argparse, itertools as it, random, json, sys, collections

def require(c,m):
    if not c: raise RuntimeError(m)
def powers(n):
    for k in range(n+1): yield from it.combinations(range(n),k)
def submasks(x):
    y=x
    while True:
        yield y
        if y==0:return
        y=(y-1)&x

def parity_audit():
    rows=[]
    for k in range(2,9):
        groups=[[],[]]
        for bits in it.product(range(2),repeat=k):
            groups[sum(bits)%2].append(sum(1<<(2*j+b) for j,b in enumerate(bits)))
        counts=[collections.Counter(z for r in g for z in submasks(r)) for g in groups]
        low=[x for x in range(1<<(2*k)) if x.bit_count()<k]
        require(all(counts[0][x]==counts[1][x] for x in low),'lower order')
        require(len(counts[0])==len(counts[1])==3**k-2**(k-1),'cardinality')
        loss=set(counts[0])-set(counts[1]);require(loss==set(groups[0]),'loss')
        for u in loss:
            h=u&3;rest=u^h
            require(not any(u&r==u for r in groups[1]),'single slot')
            require(any(h&r==h for r in groups[1]) and any(rest&r==rest for r in groups[1]),'joint')
        rows.append(dict(k=k,low_order_checks=len(low),old_feasible=len(counts[0]),loss=len(loss),rule_cost=len(loss),joint_cost=2))
    return rows

def oracle(m,u):
    cells={}
    for f in range(m['d']):
        if u>>f&1:cells[m['obs'][f]]=cells.get(m['obs'][f],0)|(1<<f)
    for S in powers(len(m['rules'])):
        if len(S)>m['cap']:continue
        if any(sum(m['rules'][j][a+1] for j in S)>b for a,b in enumerate(m['budgets'])):continue
        if all(any(m['rules'][j][0]&h==h for j in S) for h in cells.values()):return True
    return False

def apply(base,edits,selection):
    m=json.loads(json.dumps(base));obs=[(v,) for v in m['obs']]
    for j in selection:
        e=edits[j]; t,v=e['type'],e['value']
        if t=='rule':m['rules'].append(v)
        elif t=='slot':m['cap']+=v
        elif t=='budget':m['budgets']=[x+y for x,y in zip(m['budgets'],v)]
        elif t=='probe':obs=[x+(v[f],) for f,x in enumerate(obs)]
        else:raise ValueError(t)
    m['obs']=obs;return m

def instances():
    rng=random.Random(74120261201)
    for idx in range(64):
        d=rng.randrange(2,6);full=(1<<d)-1
        def model():return dict(d=d,obs=[rng.randrange(3) for _ in range(d)],rules=[[rng.randrange(full+1),rng.randrange(3)] for _ in range(rng.randrange(5))],cap=rng.randrange(4),budgets=[rng.randrange(5)])
        edits=[]
        for j in range(5):
            t=('rule','slot','probe','budget')[rng.randrange(4)];v={'rule':[rng.randrange(full+1),rng.randrange(3)],'slot':rng.randrange(3),'probe':[rng.randrange(2) for _ in range(d)],'budget':[rng.randrange(3)]}[t];edits.append(dict(type=t,value=v,cost=rng.randrange(5)))
        cat=[rng.randrange(full+1) for _ in range(5)] if idx%2 else [1<<j for j in range(d)]
        yield dict(schema='CAP-7B-instance-1',name=f'7F-differential-{idx:02d}',old=model(),base=model(),edits=edits,catalogue=cat)

def main():
    p=argparse.ArgumentParser();p.add_argument('--kernel',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(a.kernel.resolve()));import producer,checker
    rows=[];proofs=[]
    for i in instances():
        U={0}
        for v in i['catalogue']: U|={x|v for x in U}
        F={u for u in U if oracle(i['old'],u)}
        choices=[]
        for S in powers(len(i['edits'])):
            m=apply(i['base'],i['edits'],S)
            if all(oracle(m,u) for u in F):choices.append(sum(i['edits'][j]['cost'] for j in S))
        want=min(choices) if choices else None
        c,metrics=producer.produce(i,shrink=False); got=checker.outcome(i,c)
        require(got['status']==('VERIFIED_IMPOSSIBLE' if want is None else 'VERIFIED_OPTIMAL') and got.get('cost')==want,'differential mismatch '+i['name'])
        rows.append(dict(name=i['name'],attainable=len(U),feasible=len(F),architectures=2**len(i['edits']),optimum=want,status=got['status']))
        proofs.append(dict(instance=i,certificate=c))
    summary={'parity':parity_audit(),'cases':len(rows),'architectures':sum(x['architectures'] for x in rows),'optimal':sum(x['optimum'] is not None for x in rows),'impossible':sum(x['optimum'] is None for x in rows)}
    for name,obj in [('summary',summary),('cases',rows),('proofs',proofs)]: (a.out/(name+'.json')).write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
