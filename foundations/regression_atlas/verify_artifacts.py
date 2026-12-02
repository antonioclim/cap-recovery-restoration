"""Offline independent verification: no call to the EPCA search procedure.
Optional fresh native build of exported, trusted C sources and all-state transition tests.
"""
import argparse,copy,csv,json,tempfile,subprocess,hashlib,collections
from pathlib import Path
from checker import verify,verify_bundle,digest,req

def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def histogram_independent(env,d):
    # Count subsets whose union is contained in each U, subtract strictly smaller exact unions.
    size=1<<d;hist=[0]*size
    for u in range(size):
        bounded=1<<sum(1 for e in env if e&u==e);s=(u-1)&u if u else 0
        total=0
        if u:
            while True:
                total+=hist[s]
                if not s:break
                s=(s-1)&u
        hist[u]=bounded-total
        req(hist[u]>=0)
    req(sum(hist)==1<<len(env));return hist

def union(env,ids):
    return sum(1<<j for j in range(max(env).bit_length()) if any(env[i]>>j&1 for i in ids))

def validate_record(rec,models):
    c=rec['contract'];a,b=rec['old'],rec['new'];env=c['contexts'];d=c['d'];req(a['d']==b['d']==d and a['budget']==b['budget']==c['budget']);req(all(type(e) is int and 0<e<1<<d for e in env));f,g=models[digest(a)],models[digest(b)];req(sorted(f)==rec['old_masks'] and sorted(g)==rec['new_masks']);hist=histogram_independent(env,d);lost=sum(hist[u] for u in f-g);row=rec['row'];req(lost==row['lost_families']);req(all(e not in f or e in g for e in env)==row['marginal_accept']);orders=[]
    for mask in range(1<<len(env)):
        inds=[i for i in range(len(env)) if mask>>i&1];u=union(env,inds)
        if u in f-g:orders.append(len(inds))
    req(len(orders)==lost and (min(orders) if orders else 0)==row['min_loss_order'],'loss/count/order mismatch')
    if lost: req(verify_bundle(rec['loss_proof'],c,a,b) and len(rec['loss_proof']['contexts'])==min(orders))
    else:req(rec['loss_proof'] is None)
    if 'epca_accept' in row:req(row['epca_accept']==(not lost) and row['old_families']==sum(hist[u] for u in f) and row['new_families']==sum(hist[u] for u in g))
    return bool(lost),1<<len(env)

def native_sources(path,records,native):
    count=0;compiled=0;cases=0
    if native:
        from native import compile_src,native_run,rule_read
    for rec in records:
        c=rec['contract'];a,b=rec['old'],rec['new'];req(verify_bundle(rec['loss_proof'],c,a,b));p=rec['safe_proof'];req(p['contract_sha']==digest(c) and p['old_sha']==p['new_sha']==digest(a));hist=histogram_independent(c['contexts'],c['d']);req({r['u'] for r in p['rows']}=={u for u,v in enumerate(hist) if v} and len(p['rows'])==sum(bool(v) for v in hist))
        for r in p['rows']:req(verify(a,r['u'],r['old'])==verify(a,r['u'],r['new']))
        for md in rec['builds']:
            stage=md['stage'];src=path/'native'/f"{rec['label']}_{stage}";arch=b if stage=='new' else a
            req(load(src/'R.json')==arch);req(load(src/'P.json')['width']==c['width']);req(h(src/'P.c')==md['P_source_sha'] and h(src/'R.c')==md['R_source_sha']);count+=2
            if native:
                with tempfile.TemporaryDirectory() as t:
                    pbin,_=compile_src((src/'P.c').read_text(),Path(t)/'P');rbin,_=compile_src((src/'R.c').read_text(),Path(t)/'R');compiled+=2;req(rule_read(rbin)==arch)
                    N=1<<c['width'];cmd=[];truth=[]
                    # Independent declarative table; no interpreter and no translator invoked.
                    for s in range(N):
                        for x in range(N):
                            for f,y in [('step',(s+x)%N),('peek',s),('reset',0)]:cmd.extend([('restore',s),(f,x)]);truth.append((y,y^5))
                    req(native_run(pbin,cmd)==truth);cases+=len(truth)
        for t in rec['trials']:
            ar=a if t['stage']=='old' else b;u=t['u'];d=t['demand'];sel=t['prepared'];req(0<=d<ar['d'] and u>>d&1 and t['observation']==ar['obs'][d]);req(len(set(sel))==len(sel)<=ar['cap'] and all(0<=i<len(ar['rules']) for i in sel));req(all(sum(ar['rules'][i][k+1] for i in sel)<=ar['budget'][k] for k in (0,1)));g=[j for j in range(ar['d']) if u>>j&1 and ar['obs'][j]==t['observation']];ok=any(all(ar['rules'][i][0]>>j&1 for j in g) for i in sel);req(t['deleted'] and t['recovered']==ok)
    for row in csv.DictReader(open(path/'module_fuzz.csv',encoding='utf-8')):
        p=path/'module_fuzz'/f"m{int(row['id']):02}.c";req(h(p)==row['source_sha']);count+=1
        if native:
            with tempfile.TemporaryDirectory() as t:
                exe,_=compile_src(p.read_text(),Path(t)/'P');compiled+=1;N=1<<int(row['width']);cmd=[];truth=[]
                for s in range(N):
                    for x in range(N):
                        for f,y in [('step',(s+x)%N),('peek',s),('reset',0)]:cmd.extend([('restore',s),(f,x)]);truth.append((y,y^5))
                req(native_run(exe,cmd)==truth);cases+=len(truth)
    return count,compiled,cases

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dir',default='results');ap.add_argument('--native',action='store_true');args=ap.parse_args();path=Path(args.dir);records=load(path/'atlas.json');sparse=load(path/'sparse_atlas.json');models={};decisions=0;bad=None;good=None
    for item in load(path/'coverage_certificates.json'):
        a=item['model'];sha=digest(a);req(item['sha']==sha and sha not in models);proofs=item['proofs'];req(len(proofs)==1<<a['d']);f=set()
        for u,p in enumerate(proofs):
            ok=verify(a,u,p);decisions+=1
            if ok:
                f.add(u)
                if p['selected'] and good is None:good=(a,u,p)
            elif bad is None:bad=(a,u,p)
        req(0 in f and all(u^(1<<j) in f for u in f for j in range(a['d']) if u>>j&1),'not downward closed');models[sha]=f
    losses=comp=0
    for rec in records+sparse:
        ok,n=validate_record(rec,models);losses+=ok;comp+=n
    r0=next(r for r in records if r['row']['min_loss_order']>=2);f,g=models[digest(r0['old'])],models[digest(r0['new'])]
    for r in csv.DictReader(open(path/'context_scaling.csv',encoding='utf-8')):
        env=json.loads(r['envelopes']);hist=histogram_independent(env,int(r['d']));req(sum(hist)==int(r['families']) and sum(hist[u] for u in f-g)==int(r['lost']))
        # Independent shortest exact-union dynamic programme; scalar lengths only.
        dist={0:0}
        for e in env:
            nd=dict(dist)
            for u,k in dist.items():nd[u|e]=min(nd.get(u|e,len(env)+1),k+1)
            dist=nd
        req(min(v for u,v in dist.items() if u in f-g)==int(r['min_order']))
    tests=[]
    def reject(fn,name):
        try:fn()
        except (ValueError,TypeError,KeyError,IndexError):tests.append(name)
        else:raise RuntimeError('tamper accepted: '+name)
    a,u,p=bad;q=copy.deepcopy(p);q['layers'][-1].pop();reject(lambda:verify(a,u,q),'incomplete negative layer')
    a,u,p=good;q=copy.deepcopy(p);q['selected'].append(q['selected'][0]);reject(lambda:verify(a,u,q),'duplicate rule')
    q=copy.deepcopy(r0['loss_proof']);q['contract_sha']='0'*64;reject(lambda:verify_bundle(q,r0['contract'],r0['old'],r0['new']),'contract mismatch')
    q=copy.deepcopy(r0['loss_proof']);q['minimal']=[];reject(lambda:verify_bundle(q,r0['contract'],r0['old'],r0['new']),'missing minimality witnesses')
    sources,compiled,cases=native_sources(path,load(path/'native_results.json'),args.native)
    summary=load(path/'summary.json');req(decisions==summary['certified_decisions'] and len(models)==summary['certified_distinct_models'] and losses==summary['losses']+summary['sparse_losses'])
    print(json.dumps({'status':'PASS','distinct_models':len(models),'decisions':decisions,'regression_certificates':losses,'context_subsets_checked':comp,'source_hashes':sources,'fresh_native_compilations':compiled,'fresh_native_cases':cases,'tamper_rejections':tests},indent=2))
if __name__=='__main__':main()
