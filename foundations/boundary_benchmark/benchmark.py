"""Frozen 5B comparison; raw proof bundles, timings, oracle and memory replay."""
import argparse,csv,gzip,hashlib,json,random,time,tracemalloc,sys
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import scipy
from scipy.optimize import milp,Bounds,LinearConstraint
import model, boundary_pcec as bp, boundary_checker as bc
METHODS=['dp_cold','dp_incremental','boundary_cold','boundary_incremental','milp_certified','greedy','budget_zero']
def require(c,msg):
    if not c:raise RuntimeError(msg)
def digest_file(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write_json(p,x):Path(p).write_bytes((json.dumps(x,indent=2,sort_keys=True)+'\n').encode())
def write_csv(p,rows):
    with open(p,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def milp_decide(a,u,stats):
    d=a['d'];m=len(a['rules']);groups={}
    for j in range(d):
        if u&(1<<j):groups.setdefault(a['obs'][j],set()).add(j)
    if not groups:return True,{'kind':'yes','selected':[]}
    if m==0:
        s,p,_=model.solve(a,u,proof=True);return s,p
    mat=[];lo=[];hi=[]
    for g in groups.values():mat.append([int(all(r[0]&(1<<j) for j in g)) for r in a['rules']]);lo.append(1);hi.append(np.inf)
    mat.extend([[1]*m,[r[1] for r in a['rules']],[r[2] for r in a['rules']]]);lo.extend([-np.inf]*3);hi.extend([a['cap'],*a['budget']]);start=time.perf_counter_ns()
    r=milp(np.zeros(m),integrality=np.ones(m),bounds=Bounds(np.zeros(m),np.ones(m)),constraints=LinearConstraint(np.array(mat),np.array(lo),np.array(hi)),options={'time_limit':2.0,'mip_rel_gap':0.0});stats['milp_ns']+=time.perf_counter_ns()-start;stats['milp_calls']+=1
    if r.status==0:
        require(r.x is not None and all(abs(x-round(x))<1e-6 for x in r.x),'noninteger MILP witness');p={'kind':'yes','selected':[i for i,x in enumerate(r.x) if x>0.5]};require(bc.verify(a,u,p),'bad MILP witness');return True,p
    if r.status==2:
        stats['milp_negative_fallback']+=1;s,p,t=model.solve(a,u,proof=True);stats['expanded']+=t['expanded'];require(not s,'MILP negative disagrees with exact DP');return s,p
    stats['milp_unknown']+=1;return None,None
class Runner:
    def __init__(self,method):self.method=method;self.proofs={};self.prefix={};self.frontiers={}
    def run(self,a,b,contract):
        start=time.perf_counter_ns();stats=Counter();method=self.method;inc='incremental' in method;scheme='boundary' if method.startswith('boundary') else 'full'
        def decision(x,u,new=False):
            stats['requested']+=1
            if method=='greedy' and new:
                stats['greedy_calls']+=1;s,w=model.greedy(x,u);return (True,{'kind':'yes','selected':w}) if s else (None,None)
            if method=='budget_zero' and new and u!=0:stats['budget_unknown']+=1;return None,None
            if method=='milp_certified':return milp_decide(x,u,stats)
            key=(model.sha(x),u) if inc else None
            if inc and key in self.proofs:stats['proof_hits']+=1;return self.proofs[key]
            s,p,t=model.solve(x,u,cache=self.prefix if inc else None,proof=True);stats['dp_calls']+=1;stats['expanded']+=t['expanded'];stats['prefix_hits']+=t['hits']
            if inc:self.proofs[key]=(s,p)
            return s,p
        old=None
        if scheme=='boundary':
            key=(model.sha(a),model.sha(contract))
            if inc and key in self.frontiers:old=self.frontiers[key];stats['frontier_hits']+=1
            else:
                old=bp.make_old(a,contract,decision)
                if inc:self.frontiers[key]=old
        packet=bp.make_packet(a,b,contract,decision,lambda x,u:decision(x,u,True),scheme,old)
        generated=time.perf_counter_ns();serialized=model.canon(packet);ser_end=time.perf_counter_ns();loaded=json.loads(serialized);status=bc.check(a,b,contract,loaded);end=time.perf_counter_ns()
        result={'status':status,'generation_ns':generated-start,'serialization_ns':ser_end-generated,'checking_ns':end-ser_end,'total_ns':end-start,'proof_bytes':len(serialized),'old_rows':len(packet['old']) if scheme=='full' else len(packet['old']['positive'])+len(packet['old']['negative']),'new_rows':len(packet['new']),'proof_sha':hashlib.sha256(serialized).hexdigest(),'cache_entries':len(self.proofs),'prefix_entries':len(self.prefix)}
        result.update({k:stats[k] for k in ('requested','dp_calls','expanded','prefix_hits','proof_hits','frontier_hits','milp_calls','milp_ns','milp_negative_fallback','milp_unknown','greedy_calls','budget_unknown')});return result,packet
def oracle(seq):
    A=bc.attainable(seq['contract']);fs=[];checks=0
    for v in seq['versions']:
        d={}
        for u in sorted(A):s,_,n=model.brute(v,u);d[u]=s;checks+=n
        fs.append(d)
    rows=[]
    for i,(a,b) in enumerate(zip(fs,fs[1:])):
        loss=sorted(u for u in A if a[u] and not b[u]);gain=sorted(u for u in A if b[u] and not a[u]);rows.append({'sequence':seq['id'],'step':i,'old_feasible':sum(a.values()),'new_feasible':sum(b.values()),'attainable':len(A),'lost_unions':len(loss),'gained_unions':len(gain),'category':'mixed' if loss and gain else 'loss' if loss else 'gain' if gain else 'equal','status':'LOSS' if loss else 'PRESERVED','lost_masks':loss,'gained_masks':gain})
    return rows,checks
def main(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);root=Path(__file__).parent
    for line in (root/'PROTOCOL_LOCK.txt').read_text().splitlines():h,f=line.split();require(digest_file(root/f)==h,'frozen protocol/design mismatch')
    sequences=json.loads((root/'FROZEN_DESIGN.json').read_text());orows=[];n=0
    for s in sequences:r,k=oracle(s);orows+=r;n+=k
    write_json(out/'oracle.json',{'rows':orows,'subset_checks':n});expected={(r['sequence'],r['step']):r['status'] for r in orows};rng=random.Random(20261201);timing=[];memory=[]
    with gzip.open(out/'proofs.jsonl.gz','wt',encoding='utf-8') as fp,open(out/'timing.csv','w',encoding='utf-8',newline='') as tf:
        writer=None
        for rep in range(3):
            for seq in sequences:
                runners={m:Runner(m) for m in METHODS}
                for i,(a,b) in enumerate(zip(seq['versions'],seq['versions'][1:])):
                    methods=METHODS.copy();rng.shuffle(methods)
                    for m in methods:
                        row,packet=runners[m].run(a,b,seq['contract']);actual=row['status'];exp=expected[seq['id'],i]
                        row={'rep':rep,'sequence':seq['id'],'step':i,'method':m,'expected':exp,**row};timing.append(row)
                        fp.write(json.dumps({'rep':rep,'sequence':seq['id'],'step':i,'method':m,'packet':packet},separators=(',',':'))+'\n')
                        if writer is None:writer=csv.DictWriter(tf,fieldnames=list(row));writer.writeheader()
                        writer.writerow(row);tf.flush();require(actual in (exp,'UNKNOWN'),'unsound definitive result '+str(row))
    for seq in sequences:
        for m in METHODS:
            tracemalloc.start();row,_=Runner(m).run(seq['versions'][0],seq['versions'][1],seq['contract']);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop();memory.append({'sequence':seq['id'],'method':m,'peak_python_bytes':peak,'status':row['status']})
    write_csv(out/'memory.csv',memory);by=defaultdict(list)
    for row in timing:by[row['rep'],row['sequence'],row['method']].append(row)
    cumulative=[]
    for (rep,s,m),rs in sorted(by.items()):
        cumulative_ns=0
        for r in rs:cumulative_ns+=r['total_ns'];cumulative.append({'rep':rep,'sequence':s,'method':m,'through_step':r['step'],'cumulative_ns':cumulative_ns})
    write_csv(out/'cumulative.csv',cumulative)
    summary={'pairs':len(orows),'categories':dict(Counter(r['category'] for r in orows)),'oracle_subset_checks':n,'runs':len(timing),'methods':{m:dict(Counter(r['status'] for r in timing if r['method']==m)) for m in METHODS},'python':sys.version.split()[0],'scipy':scipy.__version__}
    write_json(out/'summary.json',summary);print(json.dumps(summary,indent=2))
if __name__=='__main__':p=argparse.ArgumentParser();p.add_argument('--out',required=True);main(p.parse_args().out)
