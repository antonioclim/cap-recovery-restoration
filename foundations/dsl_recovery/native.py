"""Restricted DSL -> C compiler, external native execution. Not a general sandbox."""
import os,subprocess,shutil,time
from pathlib import Path
from dsl import need,validate,digest,write_json,read_json,file_hash
CC=os.environ.get('CAP_CC','cc')
def toolchain():
    need(shutil.which(CC) is not None,'C11 compiler required; set CAP_CC')
    return subprocess.run([CC,'--version'],check=True,capture_output=True,text=True,timeout=10).stdout.splitlines()[0]

def source(p):
    validate(p)
    lines=['#include <stdio.h>','#include <stdlib.h>','#include <string.h>', 'static unsigned f(unsigned x) {']
    for i,(op,a) in enumerate(p['code']):
        if op=='add':lines.append(f'  x = (x + {a}u) & 15u;')
        elif op=='xor':lines.append(f'  x ^= {a}u;')
        elif op=='and':lines.append(f'  x &= {a}u;')
        elif op=='rol':lines.append(f'  x = ((x << {a}u) | (x >> {4-a}u)) & 15u;')
        elif op=='lut':lines.extend([f'  static const unsigned t{i}[16] = {{'+','.join(str(v)+'u' for v in a)+'};',f'  x = t{i}[x];'])
    lines+=['  return x;','}', 'int main(int argc, char **argv) {', '  if (argc != 2) return 2;',
            '  if (!strcmp(argv[1], "all")) { for (unsigned i=0;i<16;i++) printf("%u\\n",f(i)); return 0; }',
            '  char *end; long x = strtol(argv[1],&end,10);', '  if (!*argv[1] || *end || x<0 || x>15) return 2;',
            '  printf("%u\\n", f((unsigned)x)); return 0;', '}']
    return '\n'.join(lines)+'\n'

class Native:
    def __init__(self):
        self.stats=dict(compiles=0,processes=0,domain_checks=0,inputs_checked=0);self.bindings=set();self.builds=[]
    def build(self,p,root):
        root=Path(root);root.mkdir(parents=True,exist_ok=True);name=p['name']
        write_json(root/(name+'.json'),p);(root/(name+'.c')).write_bytes(source(p).encode('utf-8'))
        target=root/(name+'.exe');subprocess.run([CC,'-std=c11','-O2','-Wall','-Wextra','-Werror',str(root/(name+'.c')),'-o',str(target)],check=True,capture_output=True,timeout=20)
        self.stats['compiles']+=1
        m={'dsl_sha256':digest(p),'source_sha256':file_hash(root/(name+'.c')),'binary_sha256':file_hash(target)}
        write_json(root/(name+'.binding.json'),m);key=tuple(m[k] for k in ('dsl_sha256','source_sha256','binary_sha256'));self.bindings.add(key)
        try: got=self.check(root,name)
        except BaseException:
            self.bindings.discard(key);raise
        self.builds.append({'program':p,'binding':m,'native_outputs':list(got),'binary_bytes':target.stat().st_size});return m
    def exists(self,root,name):
        root=Path(root);return all((root/(name+s)).is_file() for s in ('.json','.c','.exe','.binding.json'))
    def remove(self,root,name):
        for s in ('.json','.c','.exe','.binding.json'):(Path(root)/(name+s)).unlink(missing_ok=True)
    def bind(self,root,name):
        root=Path(root);need(self.exists(root,name),f'{name} absent');p=read_json(root/(name+'.json'));m=read_json(root/(name+'.binding.json'))
        need(p['name']==name and m['dsl_sha256']==digest(p),'DSL binding mismatch')
        need(m['source_sha256']==file_hash(root/(name+'.c')) and m['binary_sha256']==file_hash(root/(name+'.exe')),'artifact binding mismatch')
        need(tuple(m[k] for k in ('dsl_sha256','source_sha256','binary_sha256')) in self.bindings,'artifact not registered by current trusted builder')
        need((root/(name+'.c')).read_bytes()==source(p).encode(),'source differs from compiler output')
        return p
    def run(self,root,name,x):
        root=Path(root);self.bind(root,name);need(x=='all' or type(x) is int and 0<=x<16)
        out=subprocess.run([str((root/(name+'.exe')).resolve()),str(x)],check=True,capture_output=True,text=True,timeout=5).stdout
        self.stats['processes']+=1
        v=tuple(map(int,out.split()));need(len(v)==(16 if x=='all' else 1) and all(0<=i<16 for i in v),'native response malformed')
        return v if x=='all' else v[0]
    def check(self,root,name):
        p=self.bind(root,name);expect=validate(p);got=self.run(root,name,'all');need(got==expect,'native/reference divergence')
        self.stats['domain_checks']+=1;self.stats['inputs_checked']+=16;return got
