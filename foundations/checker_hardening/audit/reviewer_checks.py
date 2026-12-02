"""6A supplemental independent checks. No import of CAP solver for projection or statistics.
Run: python reviewer_checks.py RESTORED_ROOT PHASE5B_ROOT OUTPUT_DIR
Uses archived inputs; no timings of new methods or industrial inference.
"""
import csv,json,itertools,statistics,collections,sys,hashlib,copy
from pathlib import Path
R,B,O=map(Path,sys.argv[1:]); O.mkdir(parents=True,exist_ok=True)
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def read(p): return list(csv.DictReader(p.open(encoding='utf-8-sig',newline='')))
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
def write(n,x): (O/n).write_text(json.dumps(x,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def table(n,x):
    with (O/n).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(x[0]));w.writeheader();w.writerows(x)
# Independent projection by enumerating preparations AND response assignments.
# For a selected preparation and each observation, choose one prepared rule or none.
# Its realised support is the union of the rule support intersected with each
# observation fibre. All subsets of that support are guaranteed. No per-query
# coverage routine, CAP DP, or CAP proof checker is invoked.
def projected(a):
    d=a['d'];groups=collections.defaultdict(int)
    for i,o in enumerate(a['obs']):groups[o]|=1<<i
    rules=a['rules'];B,V=a['budget']; maxima={0}; prep=0; response=0
    for k in range(min(a['cap'],len(rules))+1):
        for chosen in itertools.combinations(range(len(rules)),k):
            if sum(rules[i][1] for i in chosen)>B or sum(rules[i][2] for i in chosen)>V:continue
            prep+=1; reachable={0}
            for g in groups.values():
                opts={rules[i][0]&g for i in chosen}|{0}
                # Explicit OR product, deduplicating only identical full response supports.
                reachable={x|y for x in reachable for y in opts}
            response+=len(reachable);maxima.update(reachable)
    possible=set()
    for t in maxima:
        u=t
        while True:
            possible.add(u)
            if not u:break
            u=(u-1)&t
    return possible,prep,response
cache={}; counts=collections.Counter(); resultrows=[]
def fs(a):
    k=digest(a)
    if k not in cache:cache[k]=projected(a);counts['distinct_models']+=1;counts['feasible_preparations']+=cache[k][1];counts['distinct_response_supports_per_preparation']+=cache[k][2]
    return cache[k][0]
def union(env,mask):
    ans=0
    for i,e in enumerate(env):
        if mask>>i&1:ans|=e
    return ans
P4=R/'regression_atlas/results'
for row in load(P4/'coverage_certificates.json'):
    a=row['model'];f=fs(a);need(digest(a)==row['sha'],'model hash');expected={u for u,p in enumerate(row['proofs']) if p['kind']=='yes'};need(f==expected,'projected support mismatch');counts['4B_union_decisions']+=len(row['proofs'])
for stratum,n in [('broad','atlas.json'),('stress','sparse_atlas.json')]:
    for rec in load(P4/n):
        env=rec['contract']['contexts'];f,g=fs(rec['old']),fs(rec['new']);row=rec['row'];loss=[];gain=[];old=new=0
        for m in range(1<<len(env)):
            u=union(env,m);a=u in f;b=u in g;old+=a;new+=b
            if a and not b:loss.append(m)
            if b and not a:gain.append(m)
        k=min((x.bit_count() for x in loss),default=0)
        need(sorted(f)==rec['old_masks'] and sorted(g)==rec['new_masks'],'family projection');need(len(loss)==row['lost_families'] and k==row['min_loss_order'],'loss/count/order mismatch')
        if loss:
            ids=rec['loss_proof']['contexts'];m=sum(1<<i for i in ids);need(m in loss and m.bit_count()==k,'minimum witness')
        counts['4B_labelled_family_checks']+=1<<len(env)
        resultrows.append({'stratum':stratum,'base':row['base'],'mutation':row.get('mutation','capacity'),'old_families':old,'new_families':new,'loss':len(loss),'gain':len(gain),'minimum_order':k})
table('projection_4b.csv',resultrows)
# G2 semantic decisions reconstructed independently; then enforce exact-method completeness,
# stronger than the general definitive-decision-soundness condition in 5B verify_results.py.
truth={};cat=collections.Counter(); G2=load(B/'FROZEN_DESIGN.json'); raw=load(B/'results/benchmark/oracle.json')['rows']; old_rows={(r['sequence'],r['step']):r for r in raw}
for seq in G2:
    env=seq['contract']['contexts'];A={union(env,i) for i in range(1<<len(env))};sets=[fs(a)&A for a in seq['versions']]
    counts['G2_attainable_classifications']+=len(A)*len(sets)
    for i,(f,g) in enumerate(zip(sets,sets[1:])):
        key=(seq['id'],i);r=old_rows[key];need(sorted(f-g)==r['lost_masks'] and sorted(g-f)==r['gained_masks'],'G2 projection mismatch');truth[key]='LOSS' if f-g else 'PRESERVED';cat['mixed' if f-g and g-f else 'loss' if f-g else 'gain' if g-f else 'equal']+=1
exact={'dp_cold','dp_incremental','boundary_cold','boundary_incremental','milp_certified'};methods=exact|{'greedy','budget_zero'}
# Full per-run summaries plus paired ratios and sequence-level cumulative differences.
metrics=[];paired=[];seqpairs=[]; statuses={}
for run,path in [('canonical',B/'results/benchmark/timing.csv'),('development_repeat',B/'development/benchmark_repeat/timing.csv'),('clean_extraction_repeat',B/'development/clean_extraction_repeat/benchmark/timing.csv')]:
    rows=read(path);by={};need(len(rows)==840,'timing size')
    for r in rows:
        key=(int(r['rep']),r['sequence'],int(r['step']),r['method']);need(key not in by,'duplicate timing key');by[key]=r
        expect=truth[key[1:3]];need(r['expected']==expect,'expected label');need(r['status']==expect if r['method'] in exact else r['status'] in (expect,'UNKNOWN'),'method-specific decision');need(int(r['total_ns'])==sum(int(r[t]) for t in ('generation_ns','serialization_ns','checking_ns')),'time partition')
    need(set(by)=={(r,s,i,m) for r in range(3) for s,i in truth for m in methods},'incomplete design')
    statuses[run]={m:dict(collections.Counter(r['status'] for r in rows if r['method']==m)) for m in sorted(methods)}
    for m in sorted(methods):
        rr=[r for r in rows if r['method']==m];ts=[int(r['total_ns']) for r in rr];metrics.append({'run':run,'method':m,'median_ms':statistics.median(ts)/1e6,'total_ms':sum(ts)/1e6,'median_packet_bytes':statistics.median(int(r['proof_bytes']) for r in rr),'preserved':sum(r['status']=='PRESERVED' for r in rr),'loss':sum(r['status']=='LOSS' for r in rr),'unknown':sum(r['status']=='UNKNOWN' for r in rr),'old_rows':sum(int(r['old_rows']) for r in rr),'new_rows':sum(int(r['new_rows']) for r in rr),'expanded':sum(int(r['expanded']) for r in rr)})
    for m,ref in [('boundary_cold','dp_cold'),('dp_incremental','dp_cold'),('boundary_incremental','boundary_cold')]:
        keys=[(r,s,i) for r in range(3) for s,i in truth];values=[int(by[k+(m,)]['total_ns'])/int(by[k+(ref,)]['total_ns']) for k in keys];wins=0
        for rep in range(3):
            for s in sorted({s for s,i in truth}):
                aa=sum(int(by[rep,s,i,m]['total_ns']) for i in range(5));bb=sum(int(by[rep,s,i,ref]['total_ns']) for i in range(5));wins+=aa<bb;seqpairs.append({'run':run,'method':m,'reference':ref,'rep':rep,'sequence':s,'ratio_total':aa/bb,'difference_ms':(aa-bb)/1e6})
        paired.append({'run':run,'method':m,'reference':ref,'paired_median_ratio':statistics.median(values),'paired_min_ratio':min(values),'paired_max_ratio':max(values),'slower':sum(x>1 for x in values),'equal':sum(x==1 for x in values),'sequence_wins_of_24':wins})
    counts['G2_timing_rows_reaudited']+=len(rows)
table('timing_recomputed.csv',metrics);table('paired_recomputed.csv',paired);table('sequence_cumulative_recomputed.csv',seqpairs)
# Check the canonical summary values directly, not just status counts.
canon={r['method']:r for r in metrics if r['run']=='canonical'}
for row in read(B/'results/method_summary.csv'):
    c=canon[row['method']]
    for x,y in [('median_total_ms','median_ms'),('sum_total_ms','total_ms'),('median_proof_bytes','median_packet_bytes'),('old_rows_sum','old_rows'),('new_rows_sum','new_rows'),('expanded_sum','expanded')]:need(abs(float(row[x])-c[y])<1e-8,'aggregate mismatch '+row['method']+x)
# G3 support, decisions, frozen catalogue. Outcome logs corroborate but are not authentic attestations.
d=load(B/'domain_design.json');L=B/'results/ledger_final';ad=read(L/'admissions.csv');supports=load(L/'supports.json');physical=load(L/'physical_trials.json');func=load(L/'functional.json');groups=collections.defaultdict(list);support={}
for r in supports:
    k=(r['chosen'],r['fault']);need(k not in support,'duplicate support');support[k]=r['restored'];need(r['deleted_live'] and r['restored']==r['predicted'],'physical/support');need(r['restored']==bool(d['recipes'][k[0]]['support']&(1<<k[1])),'support matrix')
need(set(support)==set(itertools.product(range(5),range(4))),'support matrix incomplete')
for r in physical:groups[r['group']].append(r);need(r['deleted_live'] and r['predicted']==r['restored'],'physical logs mismatch');need(not r['restored'] or r['state_match'] and r['post_match'],'restore mismatch')
for v,ar in zip(d['variants'],ad):
    a={'d':4,'rules':[[d['recipes'][i]['support'],1,1] for i in v['recipes']],'budget':d['contract']['budget'],'cap':v['cap'],'obs':v['obs']};f=fs(a);need(v['id']==ar['variant'] and len(f)==int(ar['families']) and sum(1<<i in f for i in range(4))==int(ar['individuals']),'G3 projection');need((f==set(range(16)))==(ar['preservation']=='PRESERVED'),'G3 preservation');counts['G3_family_checks']+=16
counts['G3_physical_records']=len(physical)+len(supports)
write('reviewer_summary.json',{'status':'PASS','counts':dict(counts),'G2_categories':dict(cat),'G2_status_by_run':statuses,'G3_groups':{k:{'trials':len(v),'successes':sum(r['restored'] for r in v)} for k,v in groups.items()},'G3_support':{'trials':len(supports),'successes':sum(support.values())},'scope':'Projection oracle enumerates admissible preparations and complete response-support unions; not generic D4/CPOG benchmark. Timings reanalysed, not newly measured.'})
print((O/'reviewer_summary.json').read_text())
