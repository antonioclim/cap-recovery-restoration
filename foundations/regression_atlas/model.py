"""Finite one-shock preparation class. No runtime execution in this module."""
import hashlib,json,itertools

def need(ok,msg='invalid model'):
    if not ok: raise ValueError(msg)
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def sha(x):return hashlib.sha256(canon(x)).hexdigest()
def validate(a):
    need(type(a) is dict and set(a)=={'d','rules','cap','budget','obs'})
    d=a['d']; need(type(d) is int and 1<=d<=16)
    r=a['rules']; need(type(r) is list and len(r)<=64)
    need(type(a['cap']) is int and 0<=a['cap']<=len(r))
    need(type(a['budget']) is list and len(a['budget'])==2 and all(type(v) is int and 0<=v<=10000 for v in a['budget']))
    need(type(a['obs']) is list and len(a['obs'])==d and all(type(v) is int and 0<=v<d for v in a['obs']))
    for t in r:need(type(t) is list and len(t)==3 and all(type(v) is int for v in t) and 0<=t[0]<1<<d and 0<=t[1]<=10000 and 0<=t[2]<=10000)
    return a

def blocks(a,u):
    need(type(u) is int and 0<=u<1<<a['d']); g={}
    for j,o in enumerate(a['obs']):
        if u>>j&1:g[o]=g.get(o,0)|(1<<j)
    return [g[k] for k in sorted(g)]
def coverage(rule,bs):return sum(1<<i for i,b in enumerate(bs) if rule[0]&b==b)
def items(a,u):
    bs=blocks(a,u); return bs,[(coverage(r,bs),r[1],r[2]) for r in a['rules']]

def solve(a,u,cache=None,proof=False):
    """Exact labelled 0/1 subset DP; prefix cache scoped to complete semantic keys.
    No dominance pruning: negative certificates are complete reachable layers."""
    validate(a);bs,rs=items(a,u);full=(1<<len(bs))-1;cap=a['cap'];B,V=a['budget'];
    if not u:return True,{'kind':'yes','selected':[]}, {'expanded':0,'hits':0,'peak':1}
    layer={(0,0,0,0):()}; trace=[[[0,0,0,0]]];expanded=hits=0;peak=1
    # Cache stores exact reachable states and a valid predecessor selection for each.
    # Scope includes all bounds and each ordered effective rule prefix; no raw scenario ID assumptions.
    base=(cap,B,V,len(bs));prefix=()
    for i,(mask,c,v) in enumerate(rs):
        prefix+=( (mask,c,v), );key=(base,prefix)
        if cache is not None and key in cache:
            layer=cache[key];hits+=1
        else:
            new=dict(layer)
            if mask:
                for (s,k,b,w),sel in layer.items():
                    expanded+=1
                    if k<cap and b+c<=B and w+v<=V:
                        new.setdefault((s|mask,k+1,b+c,w+v),sel+(i,))
            layer=new
            if cache is not None:cache[key]=layer
        peak=max(peak,len(layer))
        if proof:trace.append([list(t) for t in sorted(layer)])
        for (s,k,b,w),sel in layer.items():
            if s==full:return True,{'kind':'yes','selected':list(sel)}, {'expanded':expanded,'hits':hits,'peak':peak}
    return False,{'kind':'no','layers':trace} if proof else None,{'expanded':expanded,'hits':hits,'peak':peak}

def brute(a,u):
    """Separate subset enumeration oracle using actual demands, not block encoding."""
    validate(a);d=a['d'];B,V=a['budget'];checks=0
    for k in range(a['cap']+1):
        for chosen in itertools.combinations(range(len(a['rules'])),k):
            checks+=1
            if sum(a['rules'][i][1] for i in chosen)>B or sum(a['rules'][i][2] for i in chosen)>V:continue
            ok=True
            for j in range(d):
                if not u>>j&1:continue
                if not any(all((not u>>l&1) or a['obs'][l]!=a['obs'][j] or (a['rules'][i][0]>>l&1) for l in range(d)) for i in chosen):ok=False;break
            if ok:return True,list(chosen),checks
    return False,None,checks

def greedy(a,u):
    bs,rs=items(a,u);left=(1<<len(bs))-1;B,V=a['budget'];sel=[]
    while left and len(sel)<a['cap']:
        opts=[(i,r) for i,r in enumerate(rs) if i not in sel and r[1]<=B and r[2]<=V and r[0]&left]
        if not opts:break
        # deterministic unweighted gain; costs break ties; deliberately simple baseline
        i,r=max(opts,key=lambda z:((z[1][0]&left).bit_count(),-sum(z[1][1:]),-z[0]));sel.append(i);left&=~r[0];B-=r[1];V-=r[2]
    return not left,sel

def family(a):return [solve(a,u)[0] for u in range(1<<a['d'])]
def union_hist(env,d):
    hist=[0]*(1<<d);hist[0]=1
    for e in env:
        need(type(e) is int and 0<e<1<<d)
        nxt=hist.copy()
        for u,count in enumerate(hist):nxt[u|e]+=count
        hist=nxt
    return hist

def maximal(f):
    full=len(f)-1;return [u for u,b in enumerate(f) if b and all(not f[u|1<<j] for j in range(full.bit_length()) if not u>>j&1)]
def minimal_losses(f,g):
    # loss not downward closed; minimal lost iff immediate proper subsets not lost, since f downward, g downward
    return [u for u,b in enumerate(f) if b and not g[u] and all(g[u^(1<<j)] for j in range(u.bit_length()) if u>>j&1)]
def min_context_loss(f,g,env):
    best=None
    for t in maximal(f):
        for l in minimal_losses(f,g):
            if l&t!=l:continue
            dp={0:()}
            for i,e in enumerate(env):
                if e&t!=e:continue
                for u,sel in list(dp.items()):
                    z=u|(e&l);s=sel+(i,)
                    if z not in dp or (len(s),s)<(len(dp[z]),dp[z]):dp[z]=s
            if l in dp:
                s=dp[l]
                if best is None or (len(s),s)<(len(best),best):best=s
    return best

def uof(env,inds):
    u=0
    for i in inds:u|=env[i]
    return u

def quotient_atlas(env,d):
    """Union quotient: exact labelled-family counts and a shortest context witness per union.
    O(n*2^d) mask operations; arbitrary-precision counts and witness copying cost extra.
    A shortest witness has <=d elements, by the private-demand argument.
    """
    N=1<<d;count=[0]*N;count[0]=1;best=[None]*N;best[0]=()
    for i,e in enumerate(env):
        need(type(e) is int and 0<e<N);nxt=count.copy();nb=best.copy()
        for u,q in enumerate(count):
            if not q:continue
            v=u|e;nxt[v]+=q;s=best[u]+(i,)
            if nb[v] is None or (len(s),s)<(len(nb[v]),nb[v]):nb[v]=s
        count,best=nxt,nb
    return count,best

def quotient_loss(f,g,env):
    h,b=quotient_atlas(env,(len(f)-1).bit_length());ids=[b[u] for u in range(len(f)) if h[u] and f[u] and not g[u]]
    return sum(h[u] for u in range(len(f)) if f[u] and not g[u]),min(ids,key=lambda x:(len(x),x)) if ids else None

def mobius_hist(env,d):
    """Independent exact count in O(n+d*2^d) integer operations via subset zeta/Möbius transform."""
    N=1<<d;f=[0]*N
    for e in env:need(type(e) is int and 0<e<N);f[e]+=1
    for j in range(d):
        for u in range(N):
            if u>>j&1:f[u]+=f[u^(1<<j)]
    h=[1<<k for k in f]
    for j in range(d):
        for u in range(N):
            if u>>j&1:h[u]-=h[u^(1<<j)]
    return h
