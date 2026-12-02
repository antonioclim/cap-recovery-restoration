"""Direct existential PB formulation for an explicitly supplied old boundary.
No cut generator or solver recurrence. Exact integer encoding; optional
SciPy/HiGHS diagnostic, not a proof of optimality or infeasibility.
"""
from collections import defaultdict
import json
from pathlib import Path

class PB:
    def __init__(self):self.variables=[];self.constraints=[];self.objective={};self.installed=[]
    def var(self,name):
        self.variables.append(name);return len(self.variables)
    def con(self,terms,op,rhs):
        c=defaultdict(int)
        for k,v in terms:c[k]+=v
        c={k:v for k,v in sorted(c.items()) if v}
        if not c:
            if (rhs==0 if op=='=' else rhs<=0):return
            # Encode a constant contradiction with a fresh Boolean.
            q=self.var('contradiction');self.constraints.extend([({q:1},'=',0),({q:1},'=',1)]);return
        self.constraints.append((c,op,rhs))
    def opb(self):
        if not self.variables:self.var('unused')
        def line(c):return ' '.join(f'{v:+d} x{k}' for k,v in c.items())
        return f'* #variable= {len(self.variables)} #constraint= {len(self.constraints)}\nmin: {line(self.objective) or "+0 x1"} ;\n'+''.join(f'{line(c)} {op} {rhs} ;\n' for c,op,rhs in self.constraints)
    def validate_assignment(self,bits):
        if len(bits)!=len(self.variables) or any(type(b) is not int or b not in (0,1) for b in bits):return False
        for c,op,rhs in self.constraints:
            v=sum(coef*bits[k-1] for k,coef in c.items())
            if (v!=rhs if op=='=' else v<rhs):return False
        return True
    def value(self,bits):return sum(v*bits[k-1] for k,v in self.objective.items())

def encode(i,P):
    pb=PB();base=i['base'];edits=i['edits'];d=base['d'];
    x=[pb.var(f'install[{j}]') for j in range(len(edits))];pb.installed=x;pb.objective={v:e['cost'] for v,e in zip(x,edits) if e['cost']}
    rules=[(r,None) for r in base['rules']]+[(e['value'],j) for j,e in enumerate(edits) if e['type']=='rule']
    for p in P:
        faults=[f for f in range(d) if p&(1<<f)]
        if not faults:continue
        y=[pb.var(f'prepare[{p},{r}]') for r in range(len(rules))]
        for r,(_,j) in enumerate(rules):
            if j is not None:pb.con([(x[j],1),(y[r],-1)],'>=',0)
        pb.con([(v,-1) for v in y]+[(x[j],e['value']) for j,e in enumerate(edits) if e['type']=='slot'],'>=',-base['cap'])
        for k,B in enumerate(base['budgets']):
            pb.con([(y[r],-v[0][k+1]) for r,v in enumerate(rules)]+[(x[j],e['value'][k]) for j,e in enumerate(edits) if e['type']=='budget'],'>=',-B)
        action={}
        for f in faults:
            for r,(v,j) in enumerate(rules):
                if v[0]&(1<<f):
                    a=pb.var(f'action[{p},{f},{r}]');action[f,r]=a;pb.con([(y[r],1),(a,-1)],'>=',0)
            pb.con([(a,1) for (ff,r),a in action.items() if f==ff],'=',1)
        for j,f in enumerate(faults):
            for g in faults[j+1:]:
                if base['obs'][f]!=base['obs'][g]:continue
                separation=[(x[k],1) for k,e in enumerate(edits) if e['type']=='probe' and e['value'][f]!=e['value'][g]]
                for r in range(len(rules)):
                    pair=[(action[f,r],1)] if (f,r) in action else []
                    if (g,r) in action:pair.append((action[g,r],-1))
                    if not pair:continue
                    pb.con(separation+pair,'>=',0);pb.con(separation+[(a,-v) for a,v in pair],'>=',0)
    if not pb.variables:pb.var('unused')
    return pb

def diagnostic(pb):
    import numpy as np
    from scipy.optimize import milp,Bounds,LinearConstraint
    from scipy.sparse import coo_matrix
    n=len(pb.variables);rows=[];cols=[];vals=[];lb=[];ub=[]
    for j,(c,op,rhs) in enumerate(pb.constraints):
        for k,v in c.items():rows.append(j);cols.append(k-1);vals.append(v)
        lb.append(rhs);ub.append(rhs if op=='=' else np.inf)
    A=coo_matrix((np.array(vals,dtype=float),(np.array(rows,dtype=np.int32),np.array(cols,dtype=np.int32))),shape=(len(lb),n)).tocsc()
    v=np.array([pb.objective.get(j+1,0) for j in range(n)],dtype=float)
    sol=milp(v,integrality=np.ones(n),bounds=Bounds(np.zeros(n),np.ones(n)),constraints=LinearConstraint(A,np.array(lb),np.array(ub)),options={'time_limit':30,'mip_rel_gap':0.0})
    if sol.status==2:return {'status':'NUMERIC_INFEASIBLE','objective':None}
    if sol.status!=0 or sol.x is None:return {'status':'UNKNOWN','solver_status':int(sol.status)}
    assignment=[int(round(x)) for x in sol.x]
    if not pb.validate_assignment(assignment):return {'status':'INVALID_NUMERIC_WITNESS'}
    return {'status':'NUMERIC_OPTIMAL_WITNESS_VALIDATED','objective':pb.value(assignment),'mask':sum(1<<j for j,v in enumerate(pb.installed) if assignment[v-1]),'assignment':assignment}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('instance');p.add_argument('certificate');p.add_argument('output');p.add_argument('--diagnostic',action='store_true');a=p.parse_args()
    i=json.loads(Path(a.instance).read_text());c=json.loads(Path(a.certificate).read_text());P=[r[0] for r in c['old']['positive']];pb=encode(i,P)
    Path(a.output).write_text(pb.opb(),encoding='ascii')
    if a.diagnostic:print(json.dumps(diagnostic(pb),sort_keys=True))
