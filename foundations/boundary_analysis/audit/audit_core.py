"""Independent audit of canonical 4B regression instances; no solver imports from CAP.
Usage: python audit_core.py PATH_TO_EXTRACTED_CAP_Phase4B OUTPUT_DIRECTORY
MILP is a corroborating numerical baseline, not a proof of infeasibility.
"""
import json,csv,sys,itertools,platform,time,hashlib
from pathlib import Path
from collections import Counter
from functools import reduce
from operator import or_

def req(p,m):
    if not p: raise RuntimeError(m)
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def union(es):return reduce(or_,es,0)
def subs(n):
    for i in range(1<<n):yield i

def indices(mask,n):return [i for i in range(n) if mask>>i&1]
def max_masks(F,d):return [u for u in F if all((u|1<<j) not in F for j in range(d) if not(u>>j&1))]
def lost_counts(env,F,G):
    old=new=lost=0; best=None; fs=set(); gs=set()
    for s in subs(len(env)):
        u=union(env[j] for j in indices(s,len(env)))
        if u in F:old+=1;fs.add(s)
        if u in G:new+=1;gs.add(s)
        if u in F and u not in G:lost+=1;best=min(best,s.bit_count()) if best is not None else s.bit_count()
    return old,new,lost,best or 0,fs,gs

def milp_check(a,u):
    import numpy as np
    from scipy.optimize import milp, Bounds, LinearConstraint
    m=len(a['rules']); d=a['d']; cap=a['cap']; B,V=a['budget']; rules=a['rules']
    faults=indices(u,d)
    if not faults:return True,[],0,0
    blocks=[set(j for j in faults if a['obs'][j]==o) for o in sorted({a['obs'][j] for j in faults})]
    if not m:return False,[],2,0
    matrix=[[1]*m,[r[1] for r in rules],[r[2] for r in rules]]
    lo=[-np.inf]*3; hi=[cap,B,V]
    for group in blocks:
        matrix.append([int(all(r[0]>>j&1 for j in group)) for r in rules]);lo.append(1);hi.append(np.inf)
    t=time.perf_counter_ns()
    res=milp(c=np.zeros(m),integrality=np.ones(m),bounds=Bounds(np.zeros(m),np.ones(m)),constraints=LinearConstraint(np.array(matrix,dtype=float),np.array(lo),np.array(hi)),options={'time_limit':10.0})
    dt=time.perf_counter_ns()-t
    if res.status==2:return False,[],2,dt
    if res.status!=0:return None,[],int(res.status),dt
    sol=[i for i,z in enumerate(res.x) if z>0.5]
    req(max((abs(z-round(z)) for z in res.x),default=0)<1e-5,'nonintegral MILP witness')
    req(len(sol)<=cap and sum(rules[i][1] for i in sol)<=B and sum(rules[i][2] for i in sol)<=V,'resource witness invalid')
    req(all(any(all(rules[i][0]>>j&1 for j in g) for i in sol) for g in blocks),'coverage witness invalid')
    return True,sol,0,dt

def main():
    upstream=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    records=[]
    for label,filename in [('broad','atlas.json'),('stress','sparse_atlas.json')]:
        for i,r in enumerate(read(upstream/'results'/filename)):records.append((label,i,r))
    rows=[];dup=[];boundary=[]; checks=[]; ntests=0; unknown=0; mismatches=0
    for label,i,r in records:
        c=r['contract'];env=c['contexts'];d=c['d'];F=set(r['old_masks']);G=set(r['new_masks']);
        old,new,lost,k,fs,gs=lost_counts(env,F,G); orig=r['row'];
        req(all(orig[x]==v for x,v in [('old_families',old),('new_families',new),('lost_families',lost),('min_loss_order',k)] if x in orig),str((label,i,orig)))
        # For preservation only: close the catalogue inside each maximal old feasible fault mask.
        mx=max_masks(F,d); relevant={union(e for e in env if e&t==e) for t in mx};relevant={u for u in relevant if not any(u!=v and u&v==u for v in relevant)}
        req(all(u in G for u in relevant)==(lost==0),'boundary disagreement')
        # All membership implications over labelled families; antichain certificates can be checked with these obligations.
        for s in fs-gs:
            if all((s^(1<<j)) in gs for j in indices(s,len(env))):
                Es=[env[j] for j in indices(s,len(env))]
                req(all(e & ~union(Es[:z]+Es[z+1:]) for z,e in enumerate(Es)),'private witness absent')
                req(len(Es)<=d,'private bound')
        # Deduplication changes counts but cannot change presence or shortest order of loss.
        denv=sorted(set(env)); oo,nn,ll,kk,*_=lost_counts(denv,F,G)
        req((bool(ll),kk)==(bool(lost),k),'duplicate invariant fails')
        dup.append({'stratum':label,'record':i,'labels':len(env),'distinct_envelopes':len(denv),'labelled_loss':lost,'deduplicated_loss':ll,'distinct_lost_unions':len({union(env[j] for j in indices(s,len(env))) for s in fs-gs}),'min_order':k})
        boundary.append({'stratum':label,'record':i,'old_feasible_masks':len(F),'attainable_old_masks':len({union(env[j] for j in indices(s,len(env))) for s in fs}),'boundary_obligations':len(relevant),'preserved':lost==0})
        if not lost:continue
        ids=r['loss_proof']['contexts'];u=union(env[j] for j in ids);req(len(ids)==k,'global minimum not attained')
        jobs=[('old_positive',r['old'],u,True),('new_negative',r['new'],u,False)]
        jobs.extend(('new_immediate_subset',r['new'],union(env[j] for j in ids if j!=z),True) for z in ids)
        for role,a,mask,expected in jobs:
            actual,w,status,dt=milp_check(a,mask);ntests+=1
            unknown+=actual is None;mismatches+=actual is not None and actual!=expected
            checks.append({'stratum':label,'record':i,'role':role,'mask':mask,'expected':expected,'milp_feasible':actual,'status':status,'selected':json.dumps(w),'solve_ns':dt})
        rows.append({'stratum':label,'record':i,'old_families':old,'new_families':new,'lost_families':lost,'min_loss_order':k,'witness':json.dumps(ids)})
    def dump(name,rr):
        with (out/name).open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
    for n,r in [('regressions_recount.csv',rows),('catalogue_sensitivity.csv',dup),('boundary_obligations.csv',boundary),('milp_checks.csv',checks)]:dump(n,r)
    import scipy
    summary={'python':platform.python_version(),'scipy':scipy.__version__,'records':len(records),'losses':len(rows),'loss_by_stratum_order':{str(k):v for k,v in sorted(Counter((r['stratum'],r['min_loss_order']) for r in rows).items())},'milp_checks':ntests,'milp_unknown':unknown,'milp_mismatches':mismatches,'dedup_changes_loss_count':sum(x['labelled_loss']!=x['deduplicated_loss'] for x in dup),'boundary_old_attainable_total':sum(x['attainable_old_masks'] for x in boundary),'boundary_obligations_total':sum(x['boundary_obligations'] for x in boundary),'status':'PASS' if not mismatches and not unknown else 'REVIEW'}
    write(out/'audit_summary.json',summary);print(json.dumps(summary,indent=2));req(not mismatches and not unknown,'MILP disagreement or unknown')
if __name__=='__main__':main()
