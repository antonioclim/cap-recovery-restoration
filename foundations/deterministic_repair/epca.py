"""Finite deterministic latent-scenario EPCA. No arbitrary code execution.
All model actions are total; forbidden actions go to a rejecting absorbing state.
The only randomness in this package is in the synthetic test generator.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import hashlib, json


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


@dataclass(frozen=True)
class Table:
    labels: tuple
    initial: tuple
    actions: tuple
    obs: tuple
    goal: tuple
    trans: tuple
    horizon: int
    def __post_init__(self):
        n = len(self.obs)
        assert n and len(self.labels) == len(self.initial) and len(set(self.labels)) == len(self.labels)
        assert self.actions and len(set(self.actions)) == len(self.actions) and self.horizon >= 0
        assert len(self.goal) == len(self.trans) == n
        assert all(0 <= s < n for s in self.initial)
        for s, row in enumerate(self.trans):
            assert len(row) == len(self.actions) and all(0 <= t < n for t in row)
            if self.goal[s]:
                assert all(t == s for t in row), 'goal must be absorbing'
    def data(self):
        return {'labels': self.labels, 'initial': self.initial, 'actions': self.actions,
                'obs': self.obs, 'goal': self.goal, 'trans': self.trans, 'horizon': self.horizon}
    def digest(self):
        return hashlib.sha256(canonical(self.data())).hexdigest()
    @classmethod
    def load(cls, d):
        return cls(tuple(d['labels']), tuple(d['initial']), tuple(d['actions']), tuple(d['obs']),
                   tuple(d['goal']), tuple(tuple(r) for r in d['trans']), d['horizon'])
    @property
    def universe(self):
        return (1 << len(self.labels)) - 1
    def rows(self, mask):
        assert 0 <= mask <= self.universe
        return tuple((i,s) for i,s in enumerate(self.initial) if mask >> i & 1)
    def split(self, rows):
        groups = {}
        for i,s in rows:
            groups.setdefault(self.obs[s], []).append((i,s))
        return tuple((o,tuple(groups[o])) for o in sorted(groups))
    def advance(self, rows, a):
        return tuple((i,self.trans[s][a]) for i,s in rows)


def maximal(masks):
    out = []
    for x in sorted(set(masks), key=lambda x:(-x.bit_count(),x)):
        if not any(x & y == x for y in out):
            out.append(x)
    return tuple(sorted(out))


def member(mask, antichain):
    return any(mask & m == mask for m in antichain)


def feasible_family(ac, universe):
    return tuple(x for x in range(universe+1) if member(x,ac))


def boundary(ac, universe):
    return tuple(x for x in range(1,universe+1) if not member(x,ac)
                 and all(member(x ^ (1<<i),ac) for i in range(universe.bit_length()) if x>>i&1))


def antichain(table, mask=None):
    """All maximal scenario success sets of observation-based policies.
    Partition by initial observation, then action, then next observation. Branches
    are disjoint in scenario labels; hence union and dominance pruning are exact.
    """
    if mask is None:
        mask=table.universe
    def combine(choices):
        out=(0,)
        for c in choices:
            out=maximal(x|y for x in out for y in c)
        return out
    @lru_cache(None)
    def step(rows,h):
        if h == 0:
            return (sum(1<<i for i,s in rows if table.goal[s]),)
        return maximal(x for a in range(len(table.actions))
                       for x in combine(step(r,h-1) for _,r in table.split(table.advance(rows,a))))
    return combine(step(r,table.horizon) for _,r in table.split(table.rows(mask)))


def decision(table, mask):
    """Independent AND/OR decision recursion; a shared proof DAG, with
    contextual node IDs. Positive: one action, every observation branch.
    Negative: one losing observation branch for every available action.
    """
    nodes={}
    def add(ok,p):
        i=str(len(nodes)); nodes[i]=p; return ok,i
    @lru_cache(None)
    def node(rows,h):
        if h==0:
            bad=next((i for i,s in rows if not table.goal[s]), None)
            return add(True, {'kind':'yes_leaf'}) if bad is None else add(False,{'kind':'no_leaf','scenario':bad})
        failures={}
        for a in range(len(table.actions)):
            success={}
            for o,r in table.split(table.advance(rows,a)):
                ok,p=node(r,h-1)
                if not ok:
                    failures[str(a)]={'obs':o,'proof':p}
                    break
                success[o]=p
            else:
                return add(True,{'kind':'yes','action':a,'branches':success})
        return add(False,{'kind':'no','actions':failures})
    proofs={}; result=True; root=proofs
    for o,r in table.split(table.rows(mask)):
        ok,p=node(r,table.horizon)
        if not ok:
            result=False; root={'obs':o,'proof':p}; break
        proofs[o]=p
    reachable=set()
    def visit(i):
        if i in reachable:return
        reachable.add(i); p=nodes[i]
        if p['kind']=='yes':
            for child in p['branches'].values():visit(child)
        if p['kind']=='no':
            for child in p['actions'].values():visit(child['proof'])
    if result:
        for i in root.values():visit(i)
    else: visit(root['proof'])
    return {'model_sha256':table.digest(),'mask':mask,'yes':result,'root':root,
            'nodes':{i:nodes[i] for i in sorted(reachable,key=int)}}


def minimal_loss(before_ac, after_ac):
    """Inclusion-minimal lost scenario set, or None. Not minimum cardinality."""
    x=next((m for m in before_ac if not member(m,after_ac)),None)
    if x is None:
        return None
    for i in range(x.bit_length()):
        if x>>i&1 and not member(x^(1<<i),after_ac):
            x^=1<<i
    return x


def preservation(before,after):
    assert before.labels == after.labels and before.horizon == after.horizon
    a0,a1=antichain(before),antichain(after)
    x=minimal_loss(a0,a1)
    header={'before_sha256':before.digest(),'after_sha256':after.digest()}
    if x is not None:
        return {**header,'preserves':False,'loss':x,'before_witness':decision(before,x),
                'after_refutation':decision(after,x),
                'after_immediate_subsets':[decision(after,x^(1<<i)) for i in range(x.bit_length()) if x>>i&1]}
    # Negative boundary proves the pre-state upper antichain is complete.
    return {**header,'preserves':True,'upper_maxima':list(a0),
            'before_exclusions':[decision(before,x) for x in boundary(a0,before.universe)],
            'after_witnesses':[decision(after,x) for x in a0]}


def brute_policy_family(table, mask=None):
    """Tiny reference oracle: enumerate total action assignments to the union
    of possible observation/action histories, then simulate each scenario.
    No antichain recursion or AND/OR proof construction. Guard combinatorics.
    """
    if mask is None: mask=table.universe
    rows=table.rows(mask)
    histories=set()
    def explore(s,hist,d):
        if d==table.horizon: return
        histories.add(hist)
        for a,t in enumerate(table.trans[s]):
            explore(t,hist+(a,table.obs[t]),d+1)
    for i,s in rows: explore(s,(table.obs[s],),0)
    hs=sorted(histories,key=repr)
    if len(table.actions)**len(hs)>500_000:
        raise ValueError('tiny oracle policy limit exceeded')
    success=set()
    for acts in product(range(len(table.actions)),repeat=len(hs)):
        policy=dict(zip(hs,acts)); m=0
        for i,s in rows:
            hist=(table.obs[s],)
            for _ in range(table.horizon):
                a=policy[hist]; s=table.trans[s][a]; hist+=(a,table.obs[s])
            if table.goal[s]: m|=1<<i
        success.add(m)
    return maximal(success)


def rectangle_projection(ac, nworld, ndemand, worlds):
    """Pair labels ordered (world, demand); robust family on demand labels.
    Projection intersects each policy support across all worlds in the set.
    """
    assert 0 < worlds < (1<<nworld)
    allj=(1<<ndemand)-1
    return maximal(allj & _intersection([(m>>(i*ndemand))&allj for i in range(nworld) if worlds>>i&1],allj)
                   for m in ac)


def _intersection(xs, initial):
    for x in xs: initial &= x
    return initial
