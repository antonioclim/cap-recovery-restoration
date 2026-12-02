"""Finite typed modular DSL and native C11 translation. No arbitrary source inputs."""
import json,subprocess,os,hashlib,time,random,shutil
from pathlib import Path
from model import need,sha,validate
OPS=('step','peek','reset')
FUN=('mask','mix','step','peek','reset')
def make(w=5):
    n=1<<w
    return {'width':w,'functions':{'mask':[['and',n-1],['xor',0]],'mix':[['call','mask'],['xor',5],['add',0]],'step':[['plus_state',0],['store',0],['call','mix'],['xor',0]],'peek':[['state',0],['call','mix']],'reset':[['and',0],['store',0],['call','mix']]}}
def validate_dsl(p):
    need(type(p) is dict and set(p)=={'width','functions'} and type(p['width']) is int and 3<=p['width']<=8,'invalid DSL header');n=1<<p['width'];fs=p['functions'];need(type(fs) is dict and set(fs)==set(FUN))
    for i,f in enumerate(FUN):
        code=fs[f];need(type(code) is list and 1<=len(code)<=64)
        for ins in code:
            need(type(ins) is list and len(ins)==2);op,arg=ins
            if op=='call':need(type(arg) is str and arg in FUN[:min(i,2)],'cycle or impure call')
            elif op=='lut':need(type(arg) is list and len(arg)==n and all(type(v) is int and 0<=v<n for v in arg))
            elif op in ('state','store','plus_state'):need(f in OPS and type(arg) is int and arg==0,'impure helper or invalid operand')
            elif op in ('add','xor','and','rol'):need(type(arg) is int and 0<=arg<(p['width'] if op=='rol' else n))
            else:raise ValueError('unknown instruction')
    return p

def evaluate(p,f,s,x):
    n=1<<p['width'];w=p['width']
    for op,a in p['functions'][f]:
        if op=='call':s,x=evaluate(p,a,s,x)
        elif op=='add':x=(x+a)%n
        elif op=='xor':x^=a
        elif op=='and':x&=a
        elif op=='rol':x=((x<<a)|(x>>(w-a)))%n
        elif op=='lut':x=a[x]
        elif op=='state':x=s
        elif op=='plus_state':x=(x+s)%n
        elif op=='store':s=x
    return s,x

def spec(w,f,s,x):
    # Contract is independent of instruction sequences and compiler.
    if f=='step':s=(s+x)%(1<<w)
    elif f=='reset':s=0
    elif f!='peek':raise ValueError('unknown public function')
    return s,s^5

def c_source(p):
    validate_dsl(p);n=1<<p['width'];w=p['width'];z=['#include <stdio.h>','#include <string.h>','static unsigned st;']
    for f in FUN:
        z.append(f'static unsigned {f}(unsigned x) {{')
        for j,(op,a) in enumerate(p['functions'][f]):
            if op=='call':z.append(f'x={a}(x);')
            elif op=='lut':z.append(f'static const unsigned t{j}[{n}]={{'+','.join(map(str,a))+f'}}; x=t{j}[x];')
            elif op=='state':z.append('x=st;')
            elif op=='store':z.append('st=x;')
            elif op=='plus_state':z.append(f'x=(x+st)&{n-1}u;')
            elif op=='add':z.append(f'x=(x+{a}u)&{n-1}u;')
            elif op=='xor':z.append(f'x^={a}u;')
            elif op=='and':z.append(f'x&={a}u;')
            elif op=='rol':z.append(f'x=((x<<{a}u)|(x>>{w-a}u))&{n-1}u;')
        z.append('return x; }')
    z.append(f'int main(void) {{ char f[16]; unsigned x,y; while(scanf("%15s %u",f,&x)==2) {{ if(x>={n}u) return 2; if(!strcmp(f,"restore")){{st=x;continue;}}')
    z.append('if(!strcmp(f,"step")) y=step(x); else if(!strcmp(f,"peek")) y=peek(x); else if(!strcmp(f,"reset")) y=reset(x); else return 3; printf("%u %u\\n",st,y); } return 0; }')
    return '\n'.join(z)+'\n'

def rule_source(a):
    validate(a); lines=[f"{a['d']} {a['cap']} {a['budget'][0]} {a['budget'][1]}",' '.join(map(str,a['obs'])),str(len(a['rules']))]+[' '.join(map(str,r)) for r in a['rules']]
    return '#include <stdio.h>\nint main(void) {\n'+''.join('puts("'+s+'");\n' for s in lines)+'return 0;\n}\n'

def write(p,b):Path(p).write_bytes(b.encode() if isinstance(b,str) else b)
def jsonwrite(p,v):write(p,json.dumps(v,sort_keys=True,indent=2)+'\n')
def filehash(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def compile_src(src,base):
    base=Path(base);cp=base.with_suffix('.c');exe=base.with_suffix('.exe');write(cp,src);start=time.perf_counter_ns()
    subprocess.run([os.environ.get('CAP_CC','gcc'),'-std=c11','-O2','-Wall','-Wextra',str(cp),'-o',str(exe)],check=True,capture_output=True,timeout=30)
    return exe,time.perf_counter_ns()-start

def native_run(exe,commands):
    inp=''.join(f'{f} {x}\n' for f,x in commands);r=subprocess.run([str(Path(exe).resolve())],input=inp,text=True,capture_output=True,check=True,timeout=20)
    return [tuple(map(int,l.split())) for l in r.stdout.splitlines()]
def rule_read(exe):
    rows=subprocess.check_output([str(Path(exe).resolve())],text=True,timeout=10).splitlines();d,c,b,v=map(int,rows[0].split());m=int(rows[2]);need(len(rows)==m+3)
    return validate({'d':d,'cap':c,'budget':[b,v],'obs':list(map(int,rows[1].split())),'rules':[list(map(int,l.split())) for l in rows[3:]]})
def check_native(p,exe):
    validate_dsl(p);w=p['width'];N=1<<w;cmd=[];truth=[]
    for s in range(N):
        for x in range(N):
            for f in OPS:
                cmd.extend([('restore',s),(f,x)]);e=spec(w,f,s,x);need(evaluate(p,f,s,x)==e,'DSL contract mismatch');truth.append(e)
    need(native_run(exe,cmd)==truth,'native semantic mismatch')
    # Persistent state, no restore between operations: different path from exhaustive transition test.
    r=random.Random(23);s=0;seq=[(r.choice(OPS),r.randrange(N)) for _ in range(256)];res=[]
    for f,x in seq:s,y=spec(w,f,s,x);res.append((s,y))
    need(native_run(exe,seq)==res,'persistent state mismatch');return len(truth),len(seq)

def transform(p,kind):
    import copy
    z=copy.deepcopy(p);n=1<<p['width']
    if kind=='simplify':
        for f,code in z['functions'].items():z['functions'][f]=[i for i in code if i not in (['xor',0],['add',0],['rol',0],['and',n-1])] or [['xor',0]]
    elif kind=='table':z['functions']['mix']=[['lut',[evaluate(p,'mix',0,x)[1] for x in range(n)]]]
    elif kind=='inline':z['functions']['step']=[i for op in z['functions']['step'] for i in (z['functions']['mix'] if op==['call','mix'] else [op])]
    elif kind=='wrong_state':z['functions']['step']=[i for i in z['functions']['step'] if i[0]!='store']
    else:raise ValueError('bad transform')
    validate_dsl(z);return z

def build_stage(root,p,a):
    root=Path(root);root.mkdir(parents=True,exist_ok=False);jsonwrite(root/'P.json',p);jsonwrite(root/'R.json',a)
    P,t=compile_src(c_source(p),root/'P');R,tr=compile_src(rule_source(a),root/'R');need(rule_read(R)==a,'native R mismatch')
    n,seq=check_native(p,P)
    return {'P_sha':filehash(P),'R_sha':filehash(R),'P_source_sha':filehash(root/'P.c'),'R_source_sha':filehash(root/'R.c'),'P_bytes':P.stat().st_size,'R_bytes':R.stat().st_size,'dsl_bytes':(root/'P.json').stat().st_size,'rule_bytes':(root/'R.json').stat().st_size,'compile_ns':t+tr,'contract_cases':n,'sequence_cases':seq}

def activate(root,stage,proof,contract,old,new,policy):
    from checker import verify
    root,stage=Path(root),Path(stage)
    need(stage.parent.resolve()==root.resolve(),'stage outside workspace');need(rule_read(stage/'R.exe')==new);p=json.loads((stage/'P.json').read_text());need(p['width']==contract['width'],'DSL width changed');check_native(p,stage/'P.exe')
    # Bind the comparison to CURRENT and a trusted local contract. Not an authenticated external registry.
    if (root/'CURRENT').exists():
        need((root/'contract.sha').read_text().strip()==sha(contract),'contract changed')
        name=(root/'CURRENT').read_text().strip();need(Path(name).name==name and name not in ('','.','..'),'invalid current')
        active=root/name;bindings=json.loads((active/'binding.json').read_text())
        need(set(bindings)=={'P.json','P.c','P.exe','R.json','R.c','R.exe'},'invalid binding list')
        for f,h in bindings.items():need(filehash(active/f)==h,'active artifact changed')
        need(rule_read(active/'R.exe')==old,'comparison not bound to active architecture')
    else:need(old==new and policy=='epca','invalid bootstrap')
    need(old['budget']==new['budget']==contract['budget'] and old['d']==new['d']==contract['d'])
    # Complete positive preservation check against all old-feasible context unions; no trust in generator's list.
    from model import union_hist
    if policy=='epca':
        hist=union_hist(contract['contexts'],contract['d']);oblig={u for u,v in enumerate(hist) if v}
        need(proof['contract_sha']==sha(contract) and proof['old_sha']==sha(old) and proof['new_sha']==sha(new))
        rows=proof['rows'];need({r['u'] for r in rows}==oblig and len(rows)==len(oblig))
        for row in rows:
            before=verify(old,row['u'],row['old']);need(not before or verify(new,row['u'],row['new']) is True,'regression')
    elif policy!='functional':raise ValueError('unknown admission')
    # Pin the stage manifest, independent of generator. Local trust only; no concurrent adversary.
    bindings={f:filehash(Path(stage)/f) for f in ('P.json','P.c','P.exe','R.json','R.c','R.exe')}
    jsonwrite(Path(stage)/'binding.json',bindings);write(root/'contract.sha',sha(contract)+'\n');write(Path(root)/'CURRENT.tmp',Path(stage).name+'\n');os.replace(Path(root)/'CURRENT.tmp',Path(root)/'CURRENT')

def recover_trial(stage,a,u,selected,demand):
    """Physical one-shock trial; pre-shock selection must cover an observation block.
    Trusted fixture and pinned recipe remain available. Native programs are not a sandbox."""
    from checker import verify
    stage=Path(stage);bind=json.loads((stage/'binding.json').read_text())
    for f,h in bind.items():need(filehash(stage/f)==h,'artifact changed')
    need(rule_read(stage/'R.exe')==a and 0<=demand<a['d'] and u>>demand&1)
    need(len(selected)<=a['cap'] and len(set(selected))==len(selected) and all(0<=i<len(a['rules']) for i in selected));need(all(sum(a['rules'][i][k+1] for i in selected)<=a['budget'][k] for k in (0,1)))
    p=json.loads((stage/'P.json').read_text());checkpoint=native_run(stage/'P.exe',[('step',7),('step',3)])[-1][0]
    # Save trusted recipe and checkpoint separately, physically remove active P source & executable.
    jsonwrite(stage/'checkpoint.json',{'state':checkpoint});jsonwrite(stage/'prepared.json',{'rules':selected,'arch_sha':sha(a)})
    for i in selected:jsonwrite(stage/f'prepared_rule_{i}.json',{'index':i,'rule':a['rules'][i],'arch_sha':sha(a)})
    for f in ('P.json','P.c','P.exe'):(stage/f).unlink()
    observed=a['obs'][demand] # supplied by the scenario driver; no hidden demand available to rule selection
    group={j for j in range(a['d']) if u>>j&1 and a['obs'][j]==observed}
    viable=[]
    for i in selected:
        need(json.loads((stage/f'prepared_rule_{i}.json').read_text())=={'index':i,'rule':a['rules'][i],'arch_sha':sha(a)},'prepared rule mismatch')
        if all(a['rules'][i][0]>>j&1 for j in group):viable.append(i)
    result={'demand':demand,'observation':a['obs'][demand],'prepared':selected,'checkpoint':checkpoint,'deleted':True,'recovered':False}
    if viable:
        jsonwrite(stage/'P.json',p);exe,_=compile_src(c_source(p),stage/'P');need(filehash(exe)==bind['P.exe'],'rebuild bytes changed');n,seq=check_native(p,exe)
        need(native_run(exe,[('restore',checkpoint),('step',2)])==[spec(p['width'],'step',checkpoint,2)],'checkpoint recovery mismatch');result.update(recovered=True,rule=viable[0],cases=n,sequence_cases=seq)
    return result
