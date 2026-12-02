"""Executable EIC adapter. File-backed components, real compiled execution,
physical deletion/reconstruction. Controller sees only public observation.
Trusted host enforces finite actions; no OS adversarial isolation claim.
"""
from pathlib import Path
import shutil,copy
from dsl import (need,write_json,read_json,digest,validate,check_programs,rule_mask,rule_program,rule_capacity,CONTRACT_SHA,NAMES,FUNCTIONAL)

class Lab:
    def __init__(self,root,programs,sp,native,env):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=False)
        self.active=self.root/'active';self.recipes=self.root/'recipes';self.evidence=self.root/'evidence';self.support=self.root/'support'
        for p in (self.active,self.recipes,self.evidence,self.support):p.mkdir()
        need(sp.n==2 and env in sp.envelopes,'unsupported context');self.native=native;self.sp=sp;self.env=env;self.log=[];self.failed=False
        self.k=0;self.ph=0;self.j=-1;self.b=sp.energy;self.v=sp.audit;self.e=sp.emergency;self.z=sp.revocations;self.d=0
        check_programs(programs,sp.capacity);need(rule_mask(programs['R'])==sp.initial_rules,'initial rule mismatch')
        self.version={name:digest(programs[name]) for name in NAMES}
        for name,p in programs.items():
            write_json(self.recipes/(self.version[name]+'.json'),p);self.native.build(p,self.active)
        for i in range(sp.n):
            if sp.initial_certs&(1<<i):self.issue(i)
        need(self.rules()==sp.initial_rules and self.certs()==sp.initial_certs)
        self.log.append({'event':'initial','versions':self.version.copy()})
    def clone(self,newroot):
        q=copy.copy(self);q.root=Path(newroot);shutil.copytree(self.root,q.root)
        q.active=q.root/'active';q.recipes=q.root/'recipes';q.evidence=q.root/'evidence';q.support=q.root/'support';q.log=copy.deepcopy(self.log);q.version=self.version.copy();return q
    def av(self):return int(self.native.exists(self.active,'G'))+2*int(self.native.exists(self.active,'P'))
    def rules(self):
        vals=self.native.run(self.active,'R','all');need(vals[0] in (0,1) and vals[1] in (0,1) and vals[2]==self.sp.capacity and not any(vals[3:]),'native rule/capacity semantics');m=vals[0]+2*vals[1];need(m.bit_count()<=vals[2]);return m
    def cert_payload(self,i):return {'contract':CONTRACT_SHA,'rule':i,'predicate':'R(i)=1; support i permits G rebuild; G(6)=7 permits P rebuild','G':self.version['G'],'P':self.version['P']}
    def cert_path(self,i):return self.evidence/(str(i)+'.json')
    def valid_cert(self,i,r=None):
        if r is None:r=self.rules()
        if not (r&(1<<i)) or not self.cert_path(i).is_file():return False
        z=read_json(self.cert_path(i));return z=={'payload':self.cert_payload(i),'sha256':digest(self.cert_payload(i))}
    def certs(self,r=None):
        if r is None:r=self.rules()
        return sum(1<<i for i in range(self.sp.n) if self.valid_cert(i,r))
    def recipe(self,name):
        p=read_json(self.recipes/(self.version[name]+'.json'));need(p['name']==name and digest(p)==self.version[name],'recipe mismatch');return p
    def issue(self,i):
        need(self.rules()&(1<<i),'inactive rule')
        # Exhaustive finite recipe semantics; trusted recovery guard is separate.
        for name in ('G','P'):need(validate(self.recipe(name))==FUNCTIONAL[name],'recipe contract mismatch')
        payload=self.cert_payload(i);write_json(self.cert_path(i),{'payload':payload,'sha256':digest(payload)})
        self.log.append({'event':'certificate_issued','rule':i,'payload':payload,'sha256':digest(payload)})
    def snapshot(self):
        if self.failed:return None
        r=self.rules();return (self.env,self.k,self.ph,self.j,r,self.certs(r),self.av(),self.b,self.v,self.e,self.z,self.d)
    def observation(self):
        if self.failed:return 'FAIL'
        env,k,ph,j,r,q,av,b,v,e,z,d=self.snapshot()
        vis='?' if not ph else str(j) if d or self.sp.sensor=='full' else str(j%2) if self.sp.sensor=='parity' else '?'
        return '|'.join(str(a) for a in (k,ph,r,q,av,b,v,e,z,d,vis))
    def terminal(self):
        if self.failed:return False
        return self.k==self.sp.rounds and self.ph==0 and self.native.run(self.active,'M',self.av())==1
    def choices(self,a):
        if self.failed or self.terminal() or a!='shock' or self.ph or self.av()!=3:return [None]
        return [(i,rev) for i in range(self.sp.n) if self.env&(1<<i) for rev in ([False,True] if self.z else [False])]
    def reject(self,a):self.failed=True;self.log.append({'event':'rejected','action':a})
    def edit(self,kind,i,r):
        bit=1<<i;new=(r|bit) if kind=='add' else r&~bit
        p=rule_program(new,self.sp.capacity);old=self.version['R'];self.version['R']=digest(p)
        write_json(self.recipes/(self.version['R']+'.json'),p);self.native.build(p,self.active)
        if kind=='drop':self.cert_path(i).unlink(missing_ok=True)
        self.b-=1
        if not self.av()&1:self.e-=1
        self.log.append({'event':'rule_rewritten','operation':kind,'rule':i,'old':old,'new':self.version['R']})
    def action(self,a,choice=None):
        if self.failed or self.terminal():return
        r=self.rules();q=self.certs(r);av=self.av();sp=self.sp
        if a=='idle':return
        if a=='shock' and self.ph==0 and av==3:
            need(choice in self.choices(a),'invalid environment choice');i,rev=choice
            for name in ('G','P'):self.native.remove(self.active,name);need(not self.native.exists(self.active,name),'failed physical deletion')
            for path in self.support.glob('*.json'):path.unlink()
            write_json(self.support/(str(i)+'.json'),{'demand':i});self.ph=1;self.j=i;self.d=0
            if rev:self.cert_path(i).unlink(missing_ok=True);self.z-=1
            self.log.append({'event':'physical_fault','demand':i,'G_absent':not self.native.exists(self.active,'G'),'P_absent':not self.native.exists(self.active,'P'),'revoked':rev});return
        if a=='diagnose' and self.ph and sp.diagnose and not self.d and self.b>=sp.diag_energy and self.v>=sp.diag_audit:
            self.b-=sp.diag_energy;self.v-=sp.diag_audit;self.d=1;self.log.append({'event':'diagnosed'});return
        if a=='repair_p' and self.ph and av==1 and self.b>=1:
            need(self.native.run(self.active,'G',6)==7,'generator did not authorise rebuild')
            m=self.native.build(self.recipe('P'),self.active);need(m['dsl_sha256']==self.version['P']);self.b-=1;self.k+=1;self.ph=0;self.j=-1;self.d=0
            self.log.append({'event':'reconstructed','component':'P','dsl_sha256':m['dsl_sha256'],'binding':m});return
        if ':' in a:
            kind,ix=a.split(':');i=int(ix);need(0<=i<sp.n);bit=1<<i
            if kind in ('add','drop') and self.b and (av&1 or self.e):
                if kind=='add' and not r&bit and r.bit_count()<sp.capacity:self.edit(kind,i,r);return
                if kind=='drop' and r&bit:self.edit(kind,i,r);return
            if kind=='certify' and r&bit and not q&bit and self.v:
                self.issue(i);self.v-=1;return
            if kind=='repair_g' and self.ph and not av&1 and i==self.j and q&bit and self.b:
                need(self.native.run(self.active,'R',i)==1 and self.valid_cert(i,r),'rule evidence invalid')
                need(read_json(self.support/(str(i)+'.json'))=={'demand':i},'support mismatch')
                m=self.native.build(self.recipe('G'),self.active);need(m['dsl_sha256']==self.version['G']);self.b-=1
                self.log.append({'event':'reconstructed','component':'G','dsl_sha256':m['dsl_sha256'],'binding':m});return
        self.reject(a)
