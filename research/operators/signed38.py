"""Construct an operator and an independently checkable proof under the weaker
promise that each axis has a consistent, initially unknown influence direction.
Unknown signs are never guessed for propagation. No monotone or unate promise
can be learned just from lack of observed violations."""
from common35 import *
from frontier37 import cones
class Contradiction(Exception):pass
def evidence(n,seen):
    # Each edge gives a reason for an influence direction.
    witness={}
    for x,b in seen.items():
        for i in range(n):
            y=x^(1<<i)
            if y not in seen or seen[y]==b:continue
            edge=(min(x,y),max(x,y))
            if i in witness and seen[witness[i][1]]!=seen[edge[1]]:raise Contradiction
            witness.setdefault(i,edge)
    return witness
def directions(n,w,seen):
    plus=sum(1<<i for i,(x,y) in w.items() if seen[y])
    minus=sum(1<<i for i,(x,y) in w.items() if not seen[y])
    return plus,minus
def closure(n,x,v,up,down,plus,minus):
    lo,hi=(plus,minus) if v else (minus,plus)
    return up[x&~hi]&down[x|lo]
def proof(n,queries):
    if type(n)!=int or not 1<=n<=12:raise ValueError('width')
    up,down=cones(n)
    if any(type(x)!=int or not 0<=x<1<<n or type(y)!=int or y not in (0,1) for x,y in queries):raise ValueError('bad query')
    seen=dict(queries)
    if len(seen)!=len(queries):raise ValueError('duplicate')
    w=evidence(n,seen)
    plus,minus=directions(n,w,seen)
    regions=[0,0]
    for x,b in queries:regions[b]|=closure(n,x,b,up,down,plus,minus)
    if regions[0]&regions[1]:raise Contradiction
    code=[]
    verified=[0,0]
    # Topological order puts less restrictive antecedents first.
    for x,y in sorted(queries,key=lambda z: (1 if z[1] else -1)*(z[0]^minus).bit_count()):
        if verified[y]>>x&1:continue
        code.append((x,y))
        verified[y]|=closure(n,x,y,up,down,plus,minus)
    assert verified==regions
    return dict(n=n,edges=[[i,*v] for i,v in w.items()],inc=plus,dec=minus,rules=code,
          total=(regions[0]|regions[1]).bit_count()==1<<n)
def expand(program):
    n=program['n']
    up,down=cones(n)
    cover=[0,0]
    for x,y in program['rules']:
        cover[y]|=closure(n,x,y,up,down,program['inc'],program['dec'])
    if cover[0]&cover[1]:raise Contradiction
    return [1 if cover[1]>>i&1 else 0 if cover[0]>>i&1 else None for i in range(1<<n)]
def run(n,read,arm='intervene',cap=None,seed=0):
    if not 1<=n<=12:raise ValueError('domain')
    rng=random.Random(seed)
    up,down=cones(n);N=1<<n;mask=(1<<N)-1
    if cap==None:cap=N
    if type(cap)!=int or cap<0:raise ValueError('cap')
    seen={}
    signs={}
    regions=[0,0]
    pos=neg=0
    trace=[]
    conflict=False
    def pay(x):
        nonlocal pos,neg,regions
        if x in seen:return seen[x]
        if len(seen)>=cap:raise StopIteration
        v=read(x)
        if type(v)!=int or v not in (0,1):raise ValueError('non-bit')
        seen[x]=v
        if (regions[1-v]>>x)&1:raise Contradiction
        new=False
        for j in range(n):
            y=x^(1<<j)
            if y not in seen or seen[y]==v:continue
            sign=seen[max(x,y)]
            if j in signs:
                if signs[j]!=sign:raise Contradiction
            else:
                signs[j]=sign
                trace.append([len(seen),j,sign,min(x,y),max(x,y)])
                new=True
        if new:
            pos=sum(1<<j for j,b in signs.items() if b)
            neg=sum(1<<j for j,b in signs.items() if not b)
            regions=[0,0]
            for a,b in seen.items():regions[b]|=closure(n,a,b,up,down,pos,neg)
        else:regions[v]|=closure(n,x,v,up,down,pos,neg)
        if regions[0]&regions[1]:raise Contradiction
        return v
    order=list(range(N));rng.shuffle(order)
    try:
        if arm=='random':
            for x in order:
                if not ((regions[0]|regions[1])>>x&1):pay(x)
        else:
            # Contrastive search: find a disagreement, bisect along an actual
            # edge, then toggle the other unknown coordinates near that edge.
            pay(0);pay(N-1)
            for a in range(n):pay(1<<a);pay((N-1)^(1<<a))
            for x in order:
                if (regions[0]|regions[1])>>x&1:continue
                y=pay(x)
                unknown=[j for j in range(n) if j not in signs]
                if not unknown:continue
                opp=next((z for z,v in seen.items() if v!=y and (z^x)&(pos|neg)==0),None)
                if opp is None:
                    u=x^(N-1-pos-neg)
                    if pay(u)!=y:opp=u
                if opp!=None:
                    u,v=x,opp
                    while (u^v).bit_count()>1:
                        part=[j for j in range(n) if (u^v)>>j&1]
                        m=u^sum(1<<j for j in part[:len(part)//2])
                        if pay(m)==seen[u]:u=m
                        else:v=m
                    for j in unknown:
                        if j not in signs:
                            pay(u^(1<<j));pay(v^(1<<j))
                if len(signs)==n:break
                if len(seen)>=max(40,N//10):break
            # Under fixed signs estimate a layer at the transition. This affects
            # the shopping order only; the proof always rechecks the actual labels.
            chain=[neg]
            for j in range(n):chain.append(chain[-1]^(1<<j))
            lo=-1;hi=n+1
            while hi-lo>1:
                k=(lo+hi)//2
                if pay(chain[k]):hi=k
                else:lo=k
            order.sort(key=lambda z:abs(2*(z^neg).bit_count()-2*hi+1))
            for x in order:
                if not ((regions[0]|regions[1])>>x&1):pay(x)
    except StopIteration:pass
    except Contradiction:conflict=True
    op=None if conflict else proof(n,list(seen.items()))
    return dict(log=list(seen.items()),trace=trace,program=op,status='CONFLICT' if conflict else 'TOTAL' if op['total'] else 'PARTIAL',allowWrite=False)

