"""Independent local rule replacement certificate checker; no solver imports."""
def check_replacement(n,old,new,protected,cert):
    if not __debug__:raise RuntimeError('do not run with -O')
    assert type(n) is int and n>=1 and type(protected) is int and 0<=protected<1<<n
    for rules in (old,new):
        for x,v,c,t in rules:
            assert all(type(z) is int for z in (x,v,c,t))
            assert 0<=x<1<<n and 0<=v<n and c>=0 and t>=0
    assert cert['protected']==protected and len(cert['plans'])==len(old)
    for (x,v,c,t),plan in zip(old,cert['plans']):
        available=x|protected; cost=0;duration=0
        assert len(plan)<=n
        for i in plan:
            assert type(i) is int and 0<=i<len(new)
            prem,head,dc,dt=new[i]
            assert available&prem==prem and not available>>head&1
            available|=1<<head;cost+=dc;duration+=dt
        assert available>>v&1 and cost<=c and duration<=t
    return True
