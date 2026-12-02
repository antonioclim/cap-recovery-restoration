"""Offline independent verification of all exported 5B packets. Execution logs are evidence, not authenticated attestations."""
import csv,gzip,hashlib,itertools,json,sys
from pathlib import Path
from collections import Counter
import boundary_checker as bc
from checker import req,digest
from ledger_domain import read_design,arch
ROOT=Path(__file__).parent

def verify_results(root):
    root=Path(root);seq={s['id']:s for s in json.loads((ROOT/'FROZEN_DESIGN.json').read_text())};B=root/'benchmark';L=root/'ledger_final';oracle=json.loads((B/'oracle.json').read_text());expected={(r['sequence'],r['step']):r['status'] for r in oracle['rows']}
    # Independent exhaustive enumeration with set supports (no producer DP, prefix cache or MILP).
    def exact(a,u):
        groups={}
        for f,o in enumerate(a['obs']):
            if u&(1<<f):groups.setdefault(o,set()).add(f)
        cov=[{f for f in range(a['d']) if r[0]&(1<<f)} for r in a['rules']]
        for k in range(a['cap']+1):
            for S in itertools.combinations(range(len(cov)),k):
                if any(sum(a['rules'][i][j+1] for i in S)>a['budget'][j] for j in (0,1)):continue
                if all(any(g<=cov[i] for i in S) for g in groups.values()):return True
        return False
    for s in seq.values():
        A=bc.attainable(s['contract']);fs=[{u for u in A if exact(v,u)} for v in s['versions']]
        for i,(a,b) in enumerate(zip(fs,fs[1:])):
            r=next(x for x in oracle['rows'] if x['sequence']==s['id'] and x['step']==i);req(r['lost_masks']==sorted(a-b) and r['gained_masks']==sorted(b-a) and r['status']==('LOSS' if a-b else 'PRESERVED'),'oracle mismatch')
    key=lambda r:(int(r['rep']),r['sequence'],int(r['step']),r['method']);rows={key(r):r for r in csv.DictReader(open(B/'timing.csv',encoding='utf-8'))};seen=set();cnt=Counter()
    req(len(rows)==840,'timing count')
    with gzip.open(B/'proofs.jsonl.gz','rt',encoding='utf-8') as fp:
        for line in fp:
            item=json.loads(line);k=key(item);req(k not in seen and k in rows,'proof key');seen.add(k);rep,s,i,m=k;a,b=seq[s]['versions'][i:i+2];p=item['packet'];status=bc.check(a,b,seq[s]['contract'],p);r=rows[k];req(status==r['status'] and status in (expected[s,i],'UNKNOWN'),'wrong decision');req(digest(p)==r['proof_sha'],'packet hash');req(int(r['total_ns'])==sum(int(r[t]) for t in ('generation_ns','serialization_ns','checking_ns')),'time partition');cnt[status]+=1
    req(seen==set(rows),'missing packet')
    d=read_design();vs={v['id']:v for v in d['variants']};base=arch(d['variants'][0],d);contract=d['contract'];packets=json.loads((L/'packets.json').read_text());fam=json.loads((L/'families.json').read_text());sup=json.loads((L/'supports.json').read_text());trials=json.loads((L/'physical_trials.json').read_text());ad=list(csv.DictReader(open(L/'admissions.csv',encoding='utf-8')))
    req(len(sup)==20 and len(fam)==112 and len(trials)==54 and set(packets)==set(vs),'domain completeness');req(len({(r['chosen'],r['fault']) for r in sup})==20,'support coverage')
    for r in sup:req(r['deleted_live'] and r['restored']==r['predicted']==bool(d['recipes'][r['chosen']]['support']&(1<<r['fault'])),'support discrepancy')
    for r in fam:req(r['feasible']==exact(arch(vs[r['variant']],d),r['u']),'domain oracle mismatch')
    for r in ad:
        v=vs[r['variant']];status=bc.check(base,arch(v,d),contract,packets[v['id']]);req(r['preservation']==status and (r['accepted']=='True')==(r['functional']=='True' and status=='PRESERVED'),'domain admission mismatch')
    for r in trials:
        a=arch(vs[r['variant']],d);p=r['chosen'];req(r['deleted_live'] and r['restored']==r['predicted']==(p is not None and bool(a['rules'][p][0]&(1<<r['fault']))),'runtime log inconsistent');req(not r['restored'] or (r['state_match'] and r['post_match']),'restore state mismatch');req(r['group']=='negative_control' or r['restored'],'positive trial failed')
    for f in ('adversarial_fast.json','adversarial_fast_O.json'):
        a=json.loads((root/f).read_text());req(a['rejections']==14 and a['positive']==2,'adversarial results')
    return {'benchmark_packets':len(seen),'benchmark_status':dict(cnt),'domain_packets':len(packets),'domain_family_checks':len(fam),'support_records':len(sup),'physical_records':len(trials),'adversarial_modes':2}
if __name__=='__main__':print(json.dumps(verify_results(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'results'),sort_keys=True,indent=2))
