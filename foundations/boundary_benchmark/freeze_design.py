import json,random,copy,sys
from pathlib import Path
R=random.Random(20261201)
def arch(d,r,c,b,obs=None):return {'d':d,'rules':r,'cap':c,'budget':b,'obs':list(range(d)) if obs is None else obs}
def variant(a,**kw):return dict(copy.deepcopy(a),**kw)
def design():
    out=[]
    def add(name,env,versions):out.append({'id':name,'contract':{'d':versions[0]['d'],'budget':versions[0]['budget'],'contexts':env,'width':4},'versions':versions})
    r=[[1<<i,1,1] for i in range(4)]; a=arch(4,r,4,[4,4]); add('capacity',[1,2,4,8,3,1],[a,variant(a,cap=3),variant(a,cap=2),variant(a,cap=4),variant(a,cap=0),variant(a,cap=4)])
    a=arch(4,[[1,1,1],[2,1,1],[4,1,1]],2,[3,3]); b=variant(a,rules=[[2,1,1],[4,1,1],[8,1,1]]); c=variant(a,rules=[[1,1,1],[4,1,1],[8,1,1]]);add('mixed',[1,2,4,8,1,12],[a,b,c,a,b,a])
    a=arch(4,r+[[3,2,2],[12,2,2]],3,[5,5]);add('observations',[1,2,4,8,5,10],[a,variant(a,obs=[0,0,2,3]),variant(a,obs=[0,0,0,0]),a,variant(a,obs=[0,1,1,3]),a])
    a=arch(4,r,3,[4,4]);add('permutation',[1,2,4,8,3,12],[variant(a,rules=r[i:]+r[:i]) for i in (0,1,2,3,0,0)])
    a=arch(5,[[1<<i,2,2] for i in range(5)],3,[1,1]);b=variant(a,rules=[[1<<i,0,0] for i in range(5)]);add('resource',[1,2,4,8,16,3],[a,b,variant(b,cap=2),a,a,b])
    a=arch(3,[[7,1,1],[1,1,1],[2,1,1],[4,1,1]],1,[3,3]);b=variant(a,rules=[[1,1,1],[2,1,1],[4,1,1]]);add('attainability',[1,1,2,3],[a,b,variant(b,cap=2),a,variant(a,rules=[[3,1,1],[4,1,1]]),a])
    for t in range(2):
        d=6; r=[[R.randrange(1,1<<d),R.randrange(1,4),R.randrange(0,4)] for _ in range(10)];a=arch(d,r,3,[6,6]);env=[1<<i for i in range(d)]+[R.randrange(1,1<<d) for _ in range(4)];vs=[a]
        for k in range(5):
            v=copy.deepcopy(vs[-1]);op=R.choice(['capacity','mask','cost','obs','permute']);i=R.randrange(len(r))
            if op=='capacity':v['cap']=max(0,min(len(r),v['cap']+R.choice([-1,1])))
            elif op=='mask':v['rules'][i][0]^=1<<R.randrange(d)
            elif op=='cost':v['rules'][i][1]=max(0,v['rules'][i][1]+R.choice([-1,1]))
            elif op=='obs':v['obs'][R.randrange(d)]=R.randrange(d)
            else:R.shuffle(v['rules'])
            vs.append(v)
        add('random'+str(t),env,vs)
    return out
if __name__=='__main__':Path(sys.argv[1]).write_bytes((json.dumps(design(),indent=2,sort_keys=True)+'\n').encode())
