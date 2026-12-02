"""Restricted, pure five-bit expression transform. No eval/exec, arbitrary input or side effects."""
import ast, json, operator, argparse
from pathlib import Path
OPS={ast.Add:operator.add,ast.BitAnd:operator.and_,ast.BitXor:operator.xor,ast.BitOr:operator.or_}
TOK={ast.Add:'+',ast.BitAnd:'&',ast.BitXor:'^',ast.BitOr:'|'}

def parse(text):
 if len(text)>256:raise ValueError('expression too long')
 tree=ast.parse(text,mode='eval').body
 def val(n,depth=0):
  if depth>16:raise ValueError('expression depth')
  if type(n) is ast.Constant and type(n.value) is int and 0<=n.value<=31:return
  if type(n) is ast.Name and n.id=='x' and type(n.ctx) is ast.Load:return
  if type(n) is ast.BinOp and type(n.op) in OPS:val(n.left,depth+1);val(n.right,depth+1);return
  raise ValueError('outside pure finite expression language')
 val(tree);return tree

def interpret(n,x):
 if type(x) is not int or not 0<=x<32:raise ValueError('state domain')
 if type(n) is ast.Constant:return n.value
 if type(n) is ast.Name:return x
 return OPS[type(n.op)](interpret(n.left,x),interpret(n.right,x))&31

def transform(n):
 if type(n) is not ast.BinOp:return n
 l,r=transform(n.left),transform(n.right)
 if type(l) is ast.Constant and type(r) is ast.Constant:return ast.Constant(OPS[type(n.op)](l.value,r.value)&31)
 if type(r) is ast.Constant and ((r.value==0 and type(n.op) in (ast.Add,ast.BitOr,ast.BitXor)) or (r.value==31 and type(n.op) is ast.BitAnd)):return l
 return ast.BinOp(left=l,op=n.op,right=r)

def cexpr(n):
 if type(n) is ast.Name:return 'x'
 if type(n) is ast.Constant:return str(n.value)+'u'
 return '(('+cexpr(n.left)+TOK[type(n.op)]+cexpr(n.right)+')&31u)'

def module_src(n,version,abi=1):
 return f'''// Generated only from validated finite expressions.
#include <cstdint>
extern "C" unsigned cap_abi() {{return {abi}u;}}
extern "C" unsigned cap_version() {{return {version}u;}}
extern "C" unsigned cap_transition(unsigned s,unsigned x,unsigned op) {{
 if(s>31u || x>31u || op>2u) return 0xffffffffu;
 if(op==0u) s=(s+x)&31u; else if(op==2u) s=0u;
 x=s; return (s<<5u)|{cexpr(n)};
}}
'''

def main(out):
 out=Path(out);out.mkdir(parents=True,exist_ok=False)
 old=parse('(((x & 31) ^ 5) + 0) ^ 0');new=transform(old);wrong=parse('x ^ 4')
 if not all(interpret(old,x)==interpret(new,x)==x^5 for x in range(32)):raise RuntimeError('transformation mismatch')
 invalid=['f(x)','x.__class__','(x:=1)','[x][0]','True','1.5','x / 2','x ** 31','y','32','-1','lambda: x','__import__("os")']
 rejected=[]
 for s in invalid:
  try:parse(s)
  except (ValueError,SyntaxError):rejected.append(s)
  else:raise RuntimeError('accepted invalid input '+s)
 for name,n,v,a in [('old',old,1,1),('updated',new,2,1),('wrong',wrong,3,1),('badabi',new,4,2)]:
  (out/(name+'.cpp')).write_text(module_src(n,v,a))
 report=dict(old=ast.unparse(ast.fix_missing_locations(old)),updated=ast.unparse(ast.fix_missing_locations(new)),inputs=32,wrong_mismatches=sum(interpret(wrong,x)!=x^5 for x in range(32)),rejected_invalid=rejected)
 (out/'ast_report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');print(json.dumps(report,sort_keys=True))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',required=True);main(p.parse_args().out)
