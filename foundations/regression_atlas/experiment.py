"""CAP4B discovery and controlled synthetic comparisons."""
import argparse,copy,csv,json,os,random,subprocess,tempfile,time,tracemalloc,shutil,platform
from pathlib import Path
from model import *
from checker import verify,verify_bundle
from native import make,transform,build_stage,activate,recover_trial,check_native,native_run,compile_src,c_source,jsonwrite,filehash,validate_dsl,spec
SEED=20261130

def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def csvwrite(path,rows):
    with open(path,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def base(r,d,m):
    return {'d':d,'rules':[[r.randrange(1,1<<d),r.randint(1,3),r.randint(0,2)] for _ in range(m)],'cap':r.randint(2,min(m,4)),'budget':[r.randint(3,8),r.randint(2,6)],'obs':list(range(d))}
def mutation(a,r,k):
    b=copy.deepcopy(a);m=len(b['rules'])
    if k=='prune':b['rules'].pop(r.randrange(m));b['cap']=min(b['cap'],m-1)
    elif k=='edge':
        i=r.randrange(m);bits=[j for j in range(b['d']) if b['rules'][i][0]>>j&1]
        if bits:b['rules'][i][0]&=~(1<<r.choice(bits))
    elif k=='capacity':b['cap']=max(0,b['cap']-1)
    elif k=='coarsen':i,j=r.sample(range(b['d']),2);b['obs'][j]=b['obs'][i]
    elif k=='cost':b['rules'][r.randrange(m)][r.choice((1,2))]+=1
    elif k=='permute':r.shuffle(b['rules'])
    return validate(b)
def make_loss(old,new,c,ids):
    env=c['contexts'];u=uof(env,ids);ok,p,_=solve(old,u,proof=True);no,q,_=solve(new,u,proof=True);require(ok and not no,'wrong loss')
    z={'contract_sha':sha(c),'old_sha':sha(old),'new_sha':sha(new),'contexts':list(ids),'union':u,'old_proof':p,'new_proof':q,'minimal':[solve(new,uof(env,[j for j in ids if j!=i]),proof=True)[1] for i in ids]};verify_bundle(z,c,old,new);return z
def all_proofs(old,new,c):
    return {'contract_sha':sha(c),'old_sha':sha(old),'new_sha':sha(new),'rows':[{'u':u,'old':solve(old,u,proof=True)[1],'new':solve(new,u,proof=True)[1]} for u,count in enumerate(union_hist(c['contexts'],c['d'])) if count]}
def evolve(a,u,seed):
    r=random.Random(seed);bs,rs=items(a,u);goal=(1<<len(bs))-1;B,V=a['budget'];m=len(rs)
    def fit(s):
        mask=0;b=v=0
        for i in s:mask|=rs[i][0];b+=rs[i][1];v+=rs[i][2]
        excess=max(0,len(s)-a['cap'])+max(0,b-B)+max(0,v-V)
        return (int(excess==0 and mask==goal),-excess,mask.bit_count(),-len(s))
    pop=[frozenset(i for i in range(m) if r.random()<.3) for _ in range(8)]
    for _ in range(8):
        pop.sort(key=lambda s:(fit(s),tuple(sorted(s))),reverse=True)
        if fit(pop[0])[0]:return True,sorted(pop[0])
        children=[]
        for _ in range(6):
            p=set(r.choice(pop[:3]));p.symmetric_difference_update({r.randrange(m)});children.append(frozenset(p))
        pop=pop[:2]+children
    return False,[]
def discovery(out):
    rng=random.Random(SEED);records=[];rows=[];counts=dict.fromkeys(('brute_queries','context_masks','dp_queries','loss_certificates','greedy_misses','greedy_false_positive','evolution_misses','evolution_false_positive','evolution_queries','dp_feasible','evolution_feasible'),0)
    for i in range(24):
        d=rng.randint(4,6);m=rng.randint(5,9);a=base(rng,d,m);env=[1<<j for j in range(d)]+[rng.randrange(1,1<<d) for _ in range(3)];c={'id':f'CAP4B-{i:02}','d':d,'budget':a['budget'],'contexts':env,'phase':'one shock; preparation; public observation; one indexed rule; checkpoint restore'}
        old=family(a);hist=union_hist(env,d)
        for u in range(1<<d):require(brute(a,u)[0]==old[u],'old oracle mismatch');counts['brute_queries']+=1
        for k in ('prune','edge','capacity','coarsen','cost','permute'):
            b=mutation(a,rng,k);new=family(b);counts['dp_queries']+=2**d
            for u in range(1<<d):
                require(brute(b,u)[0]==new[u],'new oracle mismatch');counts['brute_queries']+=1
                counts['dp_feasible']+=int(new[u]);g,sel=greedy(b,u);counts['greedy_misses']+=int(new[u] and not g);counts['greedy_false_positive']+=int(g and not new[u])
                if u in (1, (1<<d)-1):
                    e,es=evolve(b,u,SEED+i*23+u);counts['evolution_queries']+=1;counts['evolution_feasible']+=int(new[u]);counts['evolution_misses']+=int(new[u] and not e);counts['evolution_false_positive']+=int(e and not new[u])
            lost=sum(h for u,h in enumerate(hist) if old[u] and not new[u]);old_count=sum(h for u,h in enumerate(hist) if old[u]);new_count=sum(h for u,h in enumerate(hist) if new[u]);marg=all(not old[e] or new[e] for e in env);ids=min_context_loss(old,new,env)
            qloss,qids=quotient_loss(old,new,env);require(qloss==lost and (len(qids) if qids is not None else None)==(len(ids) if ids is not None else None),'quotient mismatch');ids=qids
            orders=[];exact_hist=[0]*(1<<d)
            for mask in range(1<<len(env)):
                js=[j for j in range(len(env)) if mask>>j&1];u=uof(env,js);exact_hist[u]+=1
                if old[u] and not new[u]:orders.append(len(js))
            counts['context_masks']+=1<<len(env)
            require(exact_hist==hist==mobius_hist(env,d) and len(orders)==lost and (len(ids) if ids is not None else None)==(min(orders) if orders else None),'compression mismatch')
            p=make_loss(a,b,c,ids) if ids is not None else None;counts['loss_certificates']+=int(p is not None)
            row={'base':i,'mutation':k,'d':d,'rules_before':m,'rules_after':len(b['rules']),'contexts':len(env),'old_families':old_count,'new_families':new_count,'lost_families':lost,'marginal_accept':marg,'epca_accept':not lost,'min_loss_order':len(ids) if ids is not None else 0,'synthetic_before':len(a['rules'])+a['cap'],'synthetic_after':len(b['rules'])+b['cap']}
            rows.append(row);records.append({'row':row,'contract':c,'old':a,'new':b,'old_masks':[u for u,x in enumerate(old) if x],'new_masks':[u for u,x in enumerate(new) if x],'loss_proof':p})
    csvwrite(out/'atlas.csv',rows);jsonwrite(out/'atlas.json',records);return records,counts

def timed(fn):
    t=time.perf_counter_ns();v=fn();return v,time.perf_counter_ns()-t

def scaling(out):
    rng=random.Random(SEED+1);rows=[];mem=[]
    for d,m in [(4,8),(6,12),(8,16),(10,24),(12,32)]:
        for inst in range(3):
            a=base(rng,d,m);a['cap']=min(5,m);a['budget']=[8,6]
            # Include infeasible instances as well as early success. No selection on observed runtime.
            if inst==2:
                for r in a['rules']:r[0]&=~(1<<(d-1))
            b=copy.deepcopy(a);b['rules'][-1][0]^=1;u=(1<<d)-1
            for rep in range(3):
                cache={};_,setup=timed(lambda:solve(a,u,cache,proof=True))
                tasks=[('cold',lambda:solve(b,u,proof=True)),('incremental',lambda:solve(b,u,cache,proof=True))]
                if rep%2:tasks.reverse()
                values={}
                for name,fn in tasks:
                    (result,elapsed)=timed(fn);ok,p,stats=result;_,check=timed(lambda:require(verify(b,u,p)==ok,'timed proof mismatch'));values[name]=ok
                    rows.append({'d':d,'m':m,'instance':inst,'rep':rep,'method':name,'feasible':ok,'setup_ns':setup if name=='incremental' else 0,'search_ns':elapsed,'check_ns':check,'expanded':stats['expanded'],'hits':stats['hits'],'peak_states':stats['peak'],'proof_bytes':len(canon(p))})
                require(values['cold']==values['incremental'],'incremental mismatch')
            if m<=16:require(brute(b,u)[0]==solve(b,u)[0],'scale oracle mismatch')
            tracemalloc.start();ok,p,st=solve(b,u,proof=True);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop();mem.append({'d':d,'m':m,'instance':inst,'feasible':ok,'python_peak_bytes':peak,'peak_states':st['peak'],'proof_bytes':len(canon(p))})
    csvwrite(out/'scaling_timing.csv',rows);csvwrite(out/'scaling_memory.csv',mem);return rows

def sensitivity(records,out):
    rows=[]
    for rec in records[::6]:
        a=rec['old'];hist=union_hist(rec['contract']['contexts'],a['d']);basef=family(a)
        for name,delta in [('capacity_minus',-1),('capacity_plus',1),('prep_minus',-1),('prep_plus',1),('audit_minus',-1),('audit_plus',1),('hidden',0)]:
            b=copy.deepcopy(a)
            if name.startswith('capacity'):b['cap']=max(0,min(len(b['rules']),b['cap']+delta))
            elif name.startswith('prep'):b['budget'][0]=max(0,b['budget'][0]+delta)
            elif name.startswith('audit'):b['budget'][1]=max(0,b['budget'][1]+delta)
            else:b['obs']=[0]*b['d']
            f=family(b);old=sum(h for u,h in enumerate(hist) if basef[u]);new=sum(h for u,h in enumerate(hist) if f[u]);require(new>=old if delta>0 else new<=old,'monotonicity violation');rows.append({'base':rec['row']['base'],'change':name,'old_families':old,'new_families':new,'delta':new-old})
    csvwrite(out/'sensitivity.csv',rows);return rows

def compression_large(records,out):
    rng=random.Random(SEED+2);rows=[];rec=next(x for x in records if x['row']['min_loss_order']>=2);a=rec['old'];b=rec['new'];f=family(a);g=family(b)
    for n in (16,32,64,128,256):
        env=[1<<j for j in range(a['d'])]+[rng.randrange(1,1<<a['d']) for _ in range(n-a['d'])]
        (h,best),t=timed(lambda:quotient_atlas(env,a['d']));mh,mt=timed(lambda:mobius_hist(env,a['d']));require(sum(h)==2**n and mh==h,'histogram mass');ids,t2=timed(lambda:min_context_loss(f,g,env));loss=sum(x for u,x in enumerate(h) if f[u] and not g[u]);qids=min((best[u] for u,x in enumerate(h) if x and f[u] and not g[u]),key=lambda s:(len(s),s));require(ids is not None and len(ids)==len(qids)<=a['d'],'bounded witness');rows.append({'contexts':n,'d':a['d'],'families':str(2**n),'lost':str(loss),'min_order':len(ids),'quotient_ns':t,'mobius_ns':mt,'antichain_cover_ns':t2,'envelopes':json.dumps(env,separators=(',',':'))})
    csvwrite(out/'context_scaling.csv',rows);return rows

def native_experiments(records,out):
    ho=next(x for x in records if x['row']['min_loss_order']>=2);lo=next(x for x in records if x['row']['min_loss_order']==1)
    sp=next(x for x in json.loads((out/'sparse_atlas.json').read_text()) if x['row']['min_loss_order']==4)
    results=[];timings=[];negative=[];natives=out/'native';natives.mkdir()
    with tempfile.TemporaryDirectory(prefix='cap4b-') as tmp:
        root=Path(tmp)
        for label,rec in [('joint',ho),('individual',lo),('order4',sp)]:
            a,b,c=rec['old'],rec['new'],copy.deepcopy(rec['contract']);ids=rec['loss_proof']['contexts'];u=rec['loss_proof']['union'];p=make(5 if label in ('joint','order4') else 6);c['width']=p['width'];native_loss=make_loss(a,b,c,ids);q=transform(p,'table' if label=='joint' else 'inline');ws=root/label;ws.mkdir()
            oldstage=ws/'old';newstage=ws/'new';safe=ws/'safe';meta=[]
            for st,prog,arch in [(oldstage,p,a),(newstage,q,b),(safe,transform(p,'simplify'),a)]:
                md=build_stage(st,prog,arch);time_ns=md.pop('compile_ns');meta.append({'stage':st.name,**md});timings.append({'label':label,'stage':st.name,'compile_ns':time_ns})
                target=natives/f'{label}_{st.name}';target.mkdir()
                for f in ('P.json','P.c','R.json','R.c'):shutil.copyfile(st/f,target/f)
            activate(ws,oldstage,all_proofs(a,a,c),c,a,a,'epca');activate(ws,safe,all_proofs(a,a,c),c,a,a,'epca');safe_active=(ws/'CURRENT').read_text().strip()
            try:activate(ws,newstage,all_proofs(a,b,c),c,a,b,'epca')
            except ValueError:negative.append(f'{label}: EPCA rejection')
            else:raise RuntimeError('regressive update admitted')
            require((ws/'CURRENT').read_text().strip()==safe_active,'failed stage changed current')
            scores={'old':len(a['rules'])+a['cap'],'safe':len(a['rules'])+a['cap'],'new':len(b['rules'])+b['cap']};require(min(scores,key=scores.get)=='new','greedy choice mismatch')
            # Wrong baseline architecture and contract width must be rejected before activation.
            try:activate(ws,newstage,None,c,b,b,'functional')
            except ValueError:negative.append(f'{label}: wrong active baseline')
            else:raise RuntimeError('wrong active baseline accepted')
            wrong=copy.deepcopy(c);wrong['width']+=1
            try:activate(ws,newstage,None,wrong,a,b,'functional')
            except ValueError:negative.append(f'{label}: wrong state width')
            else:raise RuntimeError('changed width accepted')
            activate(ws,newstage,None,c,a,b,'functional');require((ws/'CURRENT').read_text().strip()=='new','baseline did not activate')
            _,oldp,_=solve(a,u,proof=True);trials=[]
            for demand in range(a['d']):
                if not u>>demand&1:continue
                st=ws/f'oldtrial{demand}';shutil.copytree(oldstage,st);res=recover_trial(st,a,u,oldp['selected'],demand);require(res['recovered'],'old policy failed');trials.append({'stage':'old','u':u,**res})
            ok,sel=greedy(b,u);require(not ok,'infeasible target found by greedy')
            for demand in range(a['d']):
                if not u>>demand&1:continue
                st=ws/f'newtrial{demand}';shutil.copytree(newstage,st);res=recover_trial(st,b,u,sel,demand);trials.append({'stage':'new','u':u,**res})
            require(any(not t['recovered'] for t in trials if t['stage']=='new'),'no failed branch')
            for i in ids:
                sub=[i] if len(ids)<=2 else [j for j in ids if j!=i];v=uof(c['contexts'],sub);yes,pp,_=solve(b,v,proof=True)
                if yes:
                    for demand in range(b['d']):
                        if v>>demand&1:
                            st=ws/f'single{i}_{demand}';shutil.copytree(newstage,st);res=recover_trial(st,b,v,pp['selected'],demand);require(res['recovered'],'singleton failed');trials.append({'stage':'new_singleton' if len(ids)<=2 else 'new_leave_one_out','u':v,**res})
            # Batch timings in interleaved order. Includes launch and Python IO; not isolated algorithm latency.
            stages=[(oldstage,p),(safe,transform(p,'simplify')),(newstage,q)];cmd=[('step',j%(1<<p['width'])) for j in range(20000)];oracle=[];s=0
            for f,x in cmd:s,y=spec(p['width'],f,s,x);oracle.append((s,y))
            for rep in range(5):
                for st,prog in (stages if rep%2==0 else stages[::-1]):
                    actual,ns=timed(lambda:native_run(st/'P.exe',cmd));require(actual==oracle,'batch contract failed');timings.append({'label':label,'stage':st.name,'rep':rep,'calls':len(cmd),'batch_ns':ns})
            for st,prog in stages:
                if shutil.which('/usr/bin/time'):
                    text=''.join(f'{f} {x}\n' for f,x in cmd);p0=subprocess.run(['/usr/bin/time','-f','%M',str(st/'P.exe')],input=text,text=True,capture_output=True,check=True,timeout=20);require([tuple(map(int,l.split())) for l in p0.stdout.splitlines()]==oracle,'rss-run semantic mismatch');timings.append({'label':label,'stage':st.name,'peak_rss_kib':int(p0.stderr.strip())})
            st=ws/'tamper';shutil.copytree(oldstage,st);(st/'P.c').write_bytes(b'tamper')
            try:recover_trial(st,a,u,oldp['selected'],next(j for j in range(a['d']) if u>>j&1))
            except ValueError:negative.append(f'{label}: artefact tamper')
            else:raise RuntimeError('tamper accepted')
            results.append({'label':label,'row':rec['row'],'contract':c,'old':a,'new':b,'loss_proof':native_loss,'safe_proof':all_proofs(a,a,c),'synthetic_scores':scores,'builds':meta,'trials':trials,'safe_admitted':True,'greedy_functional_admitted':True})
        p=make();bad=transform(p,'wrong_state');exe,_=compile_src(c_source(bad),root/'bad')
        try:check_native(bad,exe)
        except ValueError:negative.append('wrong persistent state rejected')
        else:raise RuntimeError('state mutation accepted')
        bad=copy.deepcopy(p);bad['functions']['mask']=[['state',0]]
        try:validate_dsl(bad)
        except ValueError:negative.append('impure helper rejected')
        else:raise RuntimeError('impure helper accepted')
    jsonwrite(out/'native_results.json',results);jsonwrite(out/'native_timing.json',timings);return results,negative

def module_fuzz(out):
    rng=random.Random(SEED+4);rows=[];sources=out/'module_fuzz';sources.mkdir()
    with tempfile.TemporaryDirectory(prefix='cap4b-mod-') as tmp:
        for i in range(18):
            width=[4,5,6][i%3];n=1<<width;p=make(width);p=transform(p,rng.choice(['simplify','table','inline']));
            for k in range(3):
                f=rng.choice(list(p['functions']));code=p['functions'][f];pos=rng.randrange(len(code)+1);v=rng.randrange(n);shift=rng.randrange(1,width)
                seq=rng.choice([[['xor',v],['xor',v]],[['add',v],['add',(-v)%n]],[['rol',shift],['rol',width-shift]],[['lut',list(range(n))]]]);code[pos:pos]=seq
            exe,ns=compile_src(c_source(p),Path(tmp)/f'm{i:02}');ncase,nseq=check_native(p,exe);jsonwrite(sources/f'm{i:02}.json',p);(sources/f'm{i:02}.c').write_bytes(c_source(p).encode());rows.append({'id':i,'width':width,'contract_cases':ncase,'persistent_sequence':nseq,'bytes':exe.stat().st_size,'source_sha':filehash(sources/f'm{i:02}.c'),'binary_sha':filehash(exe)})
    csvwrite(out/'module_fuzz.csv',rows);return rows


def higher_order_stratum(out):
    # Separate stress stratum, deliberately sparse coverage with varying density and caps.
    # Does not alter the unconditioned 144-mutation atlas or its denominators.
    rng=random.Random(SEED+3);rows=[];details=[]
    for i in range(60):
        d=rng.randint(5,7);m=d+3;cap=rng.randint(2,4);rules=[]
        for _ in range(m):
            width=rng.choice([1,1,1,2]);mask=sum(1<<j for j in rng.sample(range(d),width));rules.append([mask,1,rng.randint(0,1)])
        a={'d':d,'rules':rules,'cap':cap,'budget':[d,d],'obs':list(range(d))};b=copy.deepcopy(a);b['cap']-=1;env=[1<<j for j in range(d)];c={'id':f'SPARSE-{i}','d':d,'budget':a['budget'],'contexts':env,'phase':'one shock; preparation; public observation; one indexed rule; checkpoint restore'}
        f=family(a);g=family(b);loss=[u for u in range(1<<d) if f[u] and not g[u]];ids=min_context_loss(f,g,env);require((len(ids) if ids is not None else None)==(min(u.bit_count() for u in loss) if loss else None),'sparse order mismatch')
        qloss,qids=quotient_loss(f,g,env);require(qloss==len(loss) and (len(qids) if qids is not None else None)==(len(ids) if ids is not None else None),'sparse quotient mismatch');ids=qids
        proof=make_loss(a,b,c,ids) if ids is not None else None
        row={'base':i,'d':d,'rules':m,'cap_before':cap,'cap_after':cap-1,'lost_families':len(loss),'min_loss_order':len(ids) if ids is not None else 0,'marginal_accept':all(not f[e] or g[e] for e in env)};rows.append(row);details.append({'row':row,'old':a,'new':b,'contract':c,'loss_proof':proof,'old_masks':[u for u,v in enumerate(f) if v],'new_masks':[u for u,v in enumerate(g) if v]})
    csvwrite(out/'sparse_atlas.csv',rows);jsonwrite(out/'sparse_atlas.json',details);return rows

def export_certificates(records,out):
    # Every demand-level decision (including no-loss cases) receives independent evidence.
    seen={};models=[];queries=0
    for rec in records:
        for side in ('old','new'):
            a=rec[side];h=sha(a)
            if h in seen:continue
            masks=set(rec[side+'_masks']);proofs=[]
            for u in range(1<<a['d']):
                ok,p,_=solve(a,u,proof=True);require(ok==(u in masks) and verify(a,u,p)==ok,'export proof invalid');proofs.append(p);queries+=1
            seen[h]=True;models.append({'sha':h,'model':a,'proofs':proofs})
    jsonwrite(out/'coverage_certificates.json',models);return len(models),queries

def frontiers(native,out):
    raw=json.loads((out/'native_timing.json').read_text());data=[];vt=[]
    import statistics
    for rec in native:
        c,a,b=rec['contract'],rec['old'],rec['new'];env=c['contexts'];hist=union_hist(env,c['d']);label=rec['label']
        for build in rec['builds']:
            name=build['stage'];z=b if name=='new' else a;f=family(z);n=sum(h for u,h in enumerate(hist) if f[u]);m=sum(f[e] for e in env);times=[r['batch_ns'] for r in raw if r['label']==label and r['stage']==name and 'batch_ns' in r];rss=[r['peak_rss_kib'] for r in raw if r['label']==label and r['stage']==name and 'peak_rss_kib' in r];costs=[];sizes=[]
            for rep in range(5):
                proof,t=timed(lambda:all_proofs(a,z,c));start=time.perf_counter_ns();loss=False
                for row in proof['rows']:
                    old=verify(a,row['u'],row['old']);new=verify(z,row['u'],row['new']);loss|=old and not new
                check=time.perf_counter_ns()-start;require(loss==(name=='new'),'frontier proof classification');costs.append(t+check);sizes.append(len(canon(proof)));vt.append({'label':label,'stage':name,'rep':rep,'generation_ns':t,'checker_ns':check,'proof_bytes':sizes[-1]})
            data.append({'label':label,'stage':name,'batch_median_ns':int(statistics.median(times)),'executable_bytes':build['P_bytes']+build['R_bytes'],'dsl_rule_bytes':build['dsl_bytes']+build['rule_bytes'],'rss_kib':rss[0] if rss else '', 'families':n,'individual_contexts':m,'verification_median_ns':int(statistics.median(costs)),'proof_bytes':sizes[0],'synthetic_score':rec['synthetic_scores'][name],'admissible':name!='new'})
    for r in data:
        # Measured timing is descriptive, not a population parameter. Separate admissible frontiers.
        def vals(x):return (x['batch_median_ns'],x['executable_bytes'],x['verification_median_ns'],-x['families'],-x['individual_contexts'])
        def dom(x,y):return all(a<=b for a,b in zip(vals(x),vals(y))) and vals(x)!=vals(y)
        r['pareto_all']=not any(dom(t,r) for t in data if t['label']==r['label']);r['pareto_admissible']=r['admissible'] and not any(dom(t,r) for t in data if t['label']==r['label'] and t['admissible'])
    csvwrite(out/'native_frontier.csv',data);csvwrite(out/'verification_timing.csv',vt)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);args=ap.parse_args();out=Path(args.out);out.mkdir(parents=True,exist_ok=False)
    records,counts=discovery(out);print('discovery complete',len(records),counts,flush=True)
    rows=scaling(out);print('scaling complete',len(rows),flush=True)
    sensitivity(records,out);cl=compression_large(records,out);print('sensitivity and context compression complete',flush=True)
    sparse=higher_order_stratum(out);print('sparse stratum complete',len(sparse),flush=True)
    native,neg=native_experiments(records,out);print('native complete',len(native),neg,flush=True)
    fuzz=module_fuzz(out);cert_models,cert_queries=export_certificates(records+json.loads((out/'sparse_atlas.json').read_text()),out);frontiers(native,out)
    losses=[x['row'] for x in records if x['row']['lost_families']];higher=[x for x in losses if x['min_loss_order']>=2]
    summary={'seed':SEED,'modular_programs':len(fuzz),'modular_contract_cases':sum(x['contract_cases'] for x in fuzz),'modular_sequence_cases':sum(x['persistent_sequence'] for x in fuzz),'sparse_models':len(sparse),'sparse_losses':sum(x['lost_families']>0 for x in sparse),'sparse_order_ge3':sum(x['min_loss_order']>=3 for x in sparse),'sparse_order_max':max(x['min_loss_order'] for x in sparse),'certified_distinct_models':cert_models,'certified_decisions':cert_queries,'models':len(records),'bases':24,'losses':len(losses),'higher_order':len(higher),'marginal_false_accept':sum(x['marginal_accept'] for x in losses),'no_loss':len(records)-len(losses),'counts':counts,'negative_tests':neg,'native_candidate_stages':sum(len(x['builds']) for x in native),'native_contract_cases_min':sum(m['contract_cases'] for x in native for m in x['builds'])+sum(t.get('cases',0) for x in native for t in x['trials']),'physical_recovery_trials':sum(len(x['trials']) for x in native),'physical_successes':sum(t['recovered'] for x in native for t in x['trials']),'timing_rows':len(rows),'context_scaling_rows':len(cl),'python':platform.python_version(),'platform':platform.machine(),'compiler':subprocess.check_output([os.environ.get('CAP_CC','gcc'),'--version'],text=True).splitlines()[0]};jsonwrite(out/'summary.json',summary);print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
