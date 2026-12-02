"""One-shot local, file-backed CAP-Lab demonstration. No network, no shell.
All writes are confined to a newly created user-selected research directory.
"""
import argparse,os,json
from pathlib import Path
from dsl import need,original,write_json,FUNCTIONAL
from native import Native,toolchain
from runtime import Lab
from rewrite import candidate,proxy
from experiment import spec_for,model,summary
from theory_tools import bundle
from checker3b import check_preservation

def demo(root,method,demand):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=False);native=Native();toolchain();p=original();base=Lab(root/'v0',p,spec_for(p),native,3);old,S0,_=model(base);options=[]
    for cmd in (0,1,2):
        q,op=candidate(p,cmd,native,base.active);lab=Lab(root/f'candidate_{cmd}',q,spec_for(q),native,3);new,S,_=model(lab);proof=bundle(old,new)
        # Checker is separate from the solver; expected hashes pinned by the local host.
        need(check_preservation(old.data(),new.data(),proof,before_hash=old.digest(),after_hash=new.digest(),contract=old.contract,expected=proof['preserves']))
        options.append((cmd,lab,new,S,proof,proxy(q),op))
    admitted=[o for o in options if method!='epca' or o[4]['preserves']];need(admitted,'no admissible candidate')
    selected=min(admitted,key=lambda o:(o[5],o[0])) if method!='functional' else next(o for o in admitted if o[0]==2)
    cmd,lab,M,S,proof,cost,op=selected
    tmp=root/'CURRENT.tmp';tmp.write_text(lab.root.name+'\n',encoding='utf-8');os.replace(tmp,root/'CURRENT');need((root/'CURRENT').read_text().strip()==lab.root.name)
    pre=lab.native.check(lab.active,'P');need(pre==FUNCTIONAL['P']);trace=[];idx={s:i for i,s in enumerate(S)}
    for a,c in [('shock',(demand,False)),(f'repair_g:{demand}',None),('repair_p',None)]:
        s=idx[lab.snapshot()];lab.action(a,c);t=idx[lab.snapshot()];need(t in M.trans[s][M.actions.index(a)] and lab.observation()==M.obs[t]);trace.append({'action':a,'choice':c,'from':s,'to':t});
        if lab.failed:break
    terminal=lab.terminal();post=list(lab.native.check(lab.active,'P')) if terminal else None
    res={'admission':method,'selected':cmd,'candidate_score':cost,'preserves':proof['preserves'],'before_options':summary(old),'after_options':summary(M),'demand':demand,'functional_before_fault':list(pre),'recovered':terminal,'functional_after_recovery':post,'events':lab.log,'trace':trace,'native_stats':native.stats}
    write_json(root/'result.json',res);write_json(root/'admission_proof.json',proof);write_json(root/'models.json',{'before':old.data(),'after':M.data(),'before_sha256':old.digest(),'after_sha256':M.digest()});print(json.dumps(res,indent=2));return res
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--workspace',required=True,type=Path);a.add_argument('--admission',choices=('epca','greedy','functional'),default='epca');a.add_argument('--demand',type=int,choices=(0,1),default=1);z=a.parse_args();demo(z.workspace,z.admission,z.demand)
