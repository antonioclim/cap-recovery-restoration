"""Finite adversarial labelled belief games. No executable code generation.
A label is fixed; adversary selects any successor at each step. Goal is terminal,
not necessarily absorbing. Unsafe transitions must enter an absorbing failure.
"""
from dataclasses import dataclass
from itertools import product
from functools import lru_cache
import json, hashlib

def require(ok, message='invalid model'):
    if not ok: raise ValueError(message)
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
@dataclass(frozen=True)
class Game:
    labels: tuple
    initial: tuple # each label has nonempty set of possible initial states
    actions: tuple
    obs: tuple
    goal: tuple
    trans: tuple # state, action, nonempty tuple of possible successor IDs
    horizon: int
    contract: str
    def __post_init__(self):
        n=len(self.obs); a=len(self.actions)
        require(n>0 and a>0 and isinstance(self.contract,str) and bool(self.contract))
        require(type(self.horizon) is int and self.horizon>=0)
        require(all(type(x) is str for x in self.labels+self.actions+self.obs))
        require(len(self.labels)==len(self.initial) and len(set(self.labels))==len(self.labels) and len(set(self.actions))==a)
        require(len(self.goal)==len(self.trans)==n and all(type(g) is bool for g in self.goal))
        for row in self.initial:
            require(bool(row) and tuple(sorted(set(row)))==row and all(type(s) is int and 0<=s<n for s in row))
        for row in self.trans:
            require(len(row)==a)
            for ts in row:
                require(bool(ts) and tuple(sorted(set(ts)))==ts and all(type(s) is int and 0<=s<n for s in ts))
    def data(self):return {k:getattr(self,k) for k in ('labels','initial','actions','obs','goal','trans','horizon','contract')}
    def digest(self):return digest(self.data())
    @classmethod
    def load(cls,d):
        return cls(tuple(d['labels']),tuple(tuple(r) for r in d['initial']),tuple(d['actions']),tuple(d['obs']),tuple(d['goal']),tuple(tuple(tuple(s) for s in r) for r in d['trans']),d['horizon'],d['contract'])
    @property
    def universe(self):return (1<<len(self.labels))-1
    def root(self,mask):
        require(type(mask) is int and 0<=mask<=self.universe)
        return tuple((j,s) for j,ss in enumerate(self.initial) if mask>>j&1 for s in ss)
    def split(self,Q):
        out={}
        for j,s in Q:out.setdefault(self.obs[s],[]).append((j,s))
        return tuple((o,tuple(sorted(set(r)))) for o,r in sorted(out.items()))
    def advance(self,Q,a):return tuple(sorted({(j,t) for j,s in Q for t in self.trans[s][a]}))
def labels(Q):return sum(1<<j for j in {j for j,s in Q})
def maximal(xs):
    out=[]
    for x in sorted(set(xs),key=lambda a:(-a.bit_count(),a)):
        if not any(x&y==x for y in out):out.append(x)
    return tuple(sorted(out))
def member(C,ac):return any(C&S==C for S in ac)
def antichain(M,mask=None):
    """Adversarial success supports: AND across branches, vacuous for absent labels."""
    if mask is None:mask=M.universe
    def merge(Q,branches,h):
        U=labels(Q); acc=(U,)
        for _,q in branches:
            lift=U & ~labels(q)
            acc=maximal(x & (s|lift) for x in acc for s in rec(q,h))
        return acc
    @lru_cache(None)
    def rec(Q,h):
        U=labels(Q)
        if h==0:return (U & ~sum(1<<j for j in {j for j,s in Q if not M.goal[s]}),)
        return maximal(v for a in range(len(M.actions)) for v in merge(Q,M.split(M.advance(Q,a)),h-1))
    Q=M.root(mask)
    return merge(Q,M.split(Q),M.horizon)

class WorkLimit(Exception):pass

class DecisionEngine:
    """Exact AND/OR proof search with in-memory dependency-indexed cache.
    Reuses only facts from its own previous validated model; not user cache input.
    New initial beliefs are always constructed; schema changes clear all caches.
    """
    def __init__(self,M):
        self.M=M; self.cache={}; self.parents={}; self.index={}; self.limit=None; self.reset_stats()
    def reset_stats(self):self.stats=dict(expanded=0,hits=0,invalidated=0,changed_facts=0)
    def _store(self,key,record,deps,children):
        self.cache[key]=(record,frozenset(deps),frozenset(children))
        for d in deps:self.index.setdefault(d,set()).add(key)
        for ch in children:self.parents.setdefault(ch,set()).add(key)
        return record
    def _eval(self,Q,h):
        k=(Q,h)
        if k in self.cache:self.stats['hits']+=1;return self.cache[k][0]
        if self.limit is not None and self.stats['expanded']>=self.limit:raise WorkLimit('node expansion budget exhausted')
        self.stats['expanded']+=1;M=self.M
        deps=set();children=set()
        if h==0:
            bad=next(((j,s) for j,s in Q if not M.goal[s]),None)
            if bad is None:deps.update(('g',s) for j,s in Q);r={'yes':True,'kind':'leaf'}
            else:deps.add(('g',bad[1]));r={'yes':False,'kind':'leaf','bad':bad}
            return self._store(k,r,deps,children)
        failures={}; fdeps=set(); fchildren=set()
        for a in range(len(M.actions)):
            p=M.advance(Q,a);branches=M.split(p)
            # Exact successor-set facts, not just edges used by a witness.
            adeps={('t',s,a) for j,s in Q}|{('o',s) for j,s in p}
            good={}; achildren=set()
            for o,q in branches:
                ch=(q,h-1);res=self._eval(*ch)
                if not res['yes']:
                    failures[str(a)]=(o,ch);fdeps.update(adeps);fchildren.add(ch);break
                good[o]=ch;achildren.add(ch)
            else:
                return self._store(k,{'yes':True,'kind':'act','action':a,'branches':good},adeps,achildren)
        return self._store(k,{'yes':False,'kind':'act','actions':failures},fdeps,fchildren)
    def update(self,M):
        old=self.M; self.reset_stats()
        if (old.labels,old.actions,len(old.obs),old.contract)!=(M.labels,M.actions,len(M.obs),M.contract):
            self.stats['invalidated']=len(self.cache);self.cache.clear();self.parents.clear();self.index.clear();self.M=M;return
        changed=set()
        for s in range(len(M.obs)):
            if M.obs[s]!=old.obs[s]:changed.add(('o',s))
            if M.goal[s]!=old.goal[s]:changed.add(('g',s))
            for a in range(len(M.actions)):
                if M.trans[s][a]!=old.trans[s][a]:changed.add(('t',s,a))
        self.stats['changed_facts']=len(changed)
        stale=set().union(*(self.index.get(d,set()) for d in changed)) if changed else set()
        todo=list(stale)
        while todo:
            for p in self.parents.get(todo.pop(),()):
                if p not in stale:stale.add(p);todo.append(p)
        for k in stale:
            r,deps,chs=self.cache.pop(k)
            for d in deps:self.index[d].discard(k)
            for ch in chs:self.parents[ch].discard(k)
        for k in stale:self.parents.pop(k,None)
        self.stats['invalidated']=len(stale);self.M=M
    def decide_bounded(self,mask,max_new_nodes):
        require(type(max_new_nodes) is int and max_new_nodes>=0)
        self.limit=self.stats['expanded']+max_new_nodes
        try:return {'status':'PROVED','certificate':self.decide(mask)}
        except WorkLimit:return {'status':'UNKNOWN','reason':'work budget exhausted'}
        finally:self.limit=None
    def decide(self,mask):
        M=self.M; root={};yes=True
        for o,Q in M.split(M.root(mask)):
            k=(Q,M.horizon)
            if not self._eval(*k)['yes']:root={'obs':o,'proof':k};yes=False;break
            root[o]=k
        nodes={}; ids={}
        def emit(k):
            if k in ids:return ids[k]
            ref=str(len(ids));ids[k]=ref
            r=self.cache[k][0];p={**r,'belief':k[0],'h':k[1]}
            if r['kind']=='act':
                if r['yes']:p['branches']={o:emit(ch) for o,ch in r['branches'].items()}
                else:p['actions']={a:{'obs':o,'proof':emit(ch)} for a,(o,ch) in r['actions'].items()}
            nodes[ref]=p;return ref
        out={o:emit(k) for o,k in root.items()} if yes else {'obs':root['obs'],'proof':emit(root['proof'])}
        return {'model_sha256':M.digest(),'contract':M.contract,'mask':mask,'yes':yes,'root':out,'nodes':nodes}

def path_oracle(M,mask):
    """Tiny independent oracle: keep every possible labelled history, no belief
    deduplication, no cache; explicit enumeration of first actions per observation."""
    def solve(paths,h):
        if h==0:return all(M.goal[p[-1]] for p in paths)
        for a in range(len(M.actions)):
            new=[p+(t,) for p in paths for t in M.trans[p[-1]][a]]
            if all(solve([p for p in new if M.obs[p[-1]]==o],h-1) for o in {M.obs[p[-1]] for p in new}):return True
        return False
    p=[(j,s) for j,ss in enumerate(M.initial) if mask>>j&1 for s in ss]
    return all(solve([x for x in p if M.obs[x[-1]]==o],M.horizon) for o in {M.obs[x[-1]] for x in p})
