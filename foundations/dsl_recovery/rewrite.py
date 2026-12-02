"""Finite transformation generator selected by the currently running native G."""
import copy
from dsl import make,table,validate,rule_program,need,check_programs,digest,rule_mask,rule_capacity

def simplify(p):
    code=[ins for ins in p['code'] if ins not in (['add',0],['xor',0],['rol',0],['and',15])]
    return make(p['name'],code or [['xor',0]])
def candidate(programs,command,native,active):
    opcode=native.run(active,'G',command);z=copy.deepcopy(programs)
    if opcode==1:z['P']=simplify(z['P'])
    elif opcode==2:z['P']=table('P',validate(z['P']))
    elif opcode==3:z['P']=table('P',validate(z['P']));z['R']=rule_program(rule_mask(z['R'])&1,rule_capacity(z['R']))
    elif opcode==4:z['G']=simplify(z['G'])
    elif opcode==5:z['M']=simplify(z['M'])
    elif opcode==6:z['R']=simplify(z['R'])
    elif opcode==8:z['R']=rule_program(rule_mask(z['R']),1)
    else:raise ValueError('unsupported rewrite command')
    check_programs(z,rule_capacity(z['R']))
    return z,{'command':command,'native_opcode':opcode,'changes':[k for k in z if digest(z[k])!=digest(programs[k])]}
def proxy(p):return sum(len(v['code']) for v in p.values())+rule_mask(p['R']).bit_count()
