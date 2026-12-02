"""Trusted finite reference semantics; no native execution or code generation."""
import hashlib,json
from pathlib import Path
N=16
NAMES=('P','G','M','R')
TYPES={'P':'u4','G':'opcode','M':'bool','R':'rulemap'}

def need(ok,msg='invalid DSL'):
    if not ok: raise ValueError(msg)

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def file_hash(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write_json(p,x):Path(p).write_bytes((json.dumps(x,sort_keys=True,indent=2)+'\n').encode('utf-8'))
def read_json(p):
    p=Path(p);need(p.stat().st_size<=65536,'oversized input')
    def unique(items):
        d={}
        for k,v in items:need(k not in d,'duplicate key');d[k]=v
        return d
    return json.loads(p.read_text(encoding='utf-8'),object_pairs_hook=unique)

def evaluate(code,x):
    need(type(x) is int and 0<=x<N)
    for op,arg in code:
        if op=='add':x=(x+arg)%N
        elif op=='xor':x=x^arg
        elif op=='and':x=x&arg
        elif op=='rol':x=((x<<arg)|(x>>(4-arg)))%N
        elif op=='lut':x=arg[x]
        else:raise ValueError('unknown instruction')
    return x

def validate(p):
    need(type(p) is dict and set(p)=={'name','input','output','code'})
    need(p['name'] in NAMES and p['input']=='u4' and p['output']==TYPES[p['name']])
    code=p['code'];need(type(code) is list and 1<=len(code)<=64)
    for ins in code:
        need(type(ins) is list and len(ins)==2)
        op,arg=ins
        if op=='lut':need(type(arg) is list and len(arg)==N and all(type(v) is int and 0<=v<N for v in arg))
        elif op in ('add','xor','and','rol'):need(type(arg) is int and 0<=arg<(4 if op=='rol' else N))
        else:raise ValueError('unknown opcode')
    result=tuple(evaluate(code,x) for x in range(N))
    bound={'u4':16,'opcode':9,'bool':2,'rulemap':3}[p['output']]
    need(all(0<=v<bound for v in result),'output type violation')
    return result

def make(name,code):
    p={'name':name,'input':'u4','output':TYPES[name],'code':code};validate(p);return p

def table(name,values):return make(name,[['lut',list(values)]])
def rule_program(mask,capacity=2):
    need(type(mask) is int and type(capacity) is int and 0<=mask<4 and 0<=capacity<=2 and mask.bit_count()<=capacity)
    return table('R',[mask&1,(mask>>1)&1,capacity]+[0]*13)
def rule_mask(p):
    v=validate(p);need(p['name']=='R' and v[0] in (0,1) and v[1] in (0,1) and v[2] in (0,1,2) and not any(v[3:]),'out-of-catalog rule');m=v[0]+2*v[1];need(m.bit_count()<=v[2]);return m
def rule_capacity(p):
    rule_mask(p);return validate(p)[2]
# Separate, declarative functional contract. R is intentionally not required to retain rules.
FUNCTIONAL={'P':tuple(((x+1)%16)^5 for x in range(N)),
            'G':(1,2,3,4,5,6,7,8,0,0,0,0,0,0,0,0),
            'M':tuple(int(x==3) for x in range(N))}
CONTRACT={'id':'CAP4A:EIC3B:U4:n=2:v2','domain':list(range(N)),
          'functional':{k:list(v) for k,v in FUNCTIONAL.items()},
          'rules':'R(0),R(1) are active rule flags; R(2) is capacity; R(3..15)=0',
          'recovery':'G and P physically absent on shock; restore exact admitted DSL; G(6)=7 authorises service rebuild'}
CONTRACT_SHA=digest(CONTRACT)
def original():
    return {'P':make('P',[['add',1],['xor',5],['xor',0],['add',0]]),
            'G':make('G',[['lut',list(FUNCTIONAL['G'])],['xor',0]]),
            'M':make('M',[['lut',list(FUNCTIONAL['M'])],['add',0]]),
            'R':make('R',[['lut',list(validate(rule_program(3)))],['xor',0]])}
def check_programs(programs,capacity):
    need(set(programs)==set(NAMES) and type(capacity) is int and 0<=capacity<=2)
    for k in NAMES:
        need(programs[k]['name']==k);v=validate(programs[k]);need(k=='R' or v==FUNCTIONAL[k],f'{k} contract mismatch')
    need(rule_capacity(programs['R'])==capacity and rule_mask(programs['R']).bit_count()<=capacity,'rule capacity mismatch')
    return True
