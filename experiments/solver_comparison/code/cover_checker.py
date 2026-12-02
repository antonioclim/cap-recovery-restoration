"""Independent checker for strictly-cheaper edit-mask cover (no producer import).
Reuse the 7B semantic proof checker primitives; new cost proof rules below."""
import checker as c

def verify(i,q,max_work=20_000_000):
 work=c.Work(c.integer(max_work,1,200_000_000,'max_work'));old,base,cat,edits,cost=c.parse_instance(i);full=(1<<len(cost))-1
 c.fields(q,'schema binding old status mask cost positive failures cover','cover certificate');c.require(q['schema']=='CAP-7C-cost-cover-1' and q['binding']==c.binding(i),'binding')
 P,oldnodes,covernodes=c.check_old(old,cat,q['old'],work);st=q['status'];c.require(st in ('OPTIMAL','IMPOSSIBLE'),'status')
 def price(x):return sum(cost[j] for j in c.bitset(x))
 if st=='OPTIMAL':
  x=c.integer(q['mask'],0,full,'solution');opt=c.integer(q['cost'],0,sum(cost),'objective');c.require(price(x)==opt,'incorrect cost');m=c.transform(base,edits,x);seen=set()
  for row in c.sequence(q['positive'],len(P),'positive'):
   c.length(row,2,'positive row');u=c.integer(row[0],0,2**base.d-1,'positive union');c.require(u in P and u not in seen,'positive obligation');seen.add(u);m.witness(u,row[1],work)
  c.require(seen==P,'missing positive')
 else:
  c.require(q['mask'] is None and q['cost'] is None and q['positive']==[],'impossible has solution');opt=None
 F=set();patchnodes=0
 for row in c.sequence(q['failures'],c.MAX_NODES,'failures'):
  work.add();c.length(row,3,'failure');y=c.integer(row[0],0,full,'failure mask');u=c.integer(row[1],1,2**base.d-1,'anchor');c.require(u in P and y not in F,'failure anchor or duplicate');F.add(y);patchnodes+=c.check_negative(c.transform(base,edits,y),[u],row[2],work)
 used=set();count=0;todo=[(q['cover'],0,full)]
 while todo:
  tr,lo,rem=todo.pop();work.add(1+len(cost));count+=1
  c.require(type(tr) is list and tr and type(tr[0]) is str,'cover syntax')
  if tr[0]=='cost':
   c.length(tr,1,'cost leaf');c.require(opt is not None and price(lo)>=opt,'unsound cost exclusion')
  elif tr[0]=='fail':
   c.length(tr,2,'failure leaf');y=c.integer(tr[1],0,full,'failure mask');c.require(y in F and (lo|rem)&y==(lo|rem),'unsound failure interval');used.add(y)
  elif tr[0]=='branch':
   c.length(tr,4,'branch');j=c.integer(tr[1],0,len(cost)-1,'branch edit');b=1<<j;c.require(rem&b!=0,'repeated branch');todo.extend([(tr[2],lo,rem^b),(tr[3],lo|b,rem^b)])
  else:raise c.Invalid('unknown interval tag')
 c.require(used==F,'unused failure evidence')
 return dict(status='VERIFIED_'+st,cost=opt,work_units=work.used,old_maxima=len(P),old_negative_nodes=oldnodes,coverage_nodes=covernodes,patch_negative_nodes=patchnodes,master_nodes=count)

def outcome(i,q,max_work=20_000_000):
 try:return verify(i,q,max_work)
 except c.Limit as e:return dict(status='UNKNOWN',reason=str(e))
 except (c.Invalid,ValueError,TypeError,KeyError,IndexError,OverflowError) as e:return dict(status='REJECTED',reason=str(e))
 except (RecursionError,MemoryError) as e:return dict(status='UNKNOWN',reason=type(e).__name__)

if __name__=='__main__':
 import sys,json
 i=c.read_json(sys.argv[1]);q=c.read_json(sys.argv[2]);r=outcome(i,q);print(json.dumps(r,sort_keys=True));sys.exit(0 if r['status'].startswith('VERIFIED_') else 3 if r['status']=='UNKNOWN' else 2)
