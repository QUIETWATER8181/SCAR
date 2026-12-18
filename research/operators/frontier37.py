"""Induce a new operation under an explicit order contract; no named operators.
An antecedent is a set of positive inputs. Every minimal positive set is necessary.
Negative maximal sets certify that the rest of the input cube is covered."""
from common35 import *
@lru_cache(6)
def cones(n):
    if type(n)!=int or not 1<=n<=12:raise ValueError('domain')
    N=1<<n
    up=[0]*N;down=[0]*N
    up[0]=(1<<N)-1;down[-1]=up[0]
    pos=[sum(1<<i for i in range(N) if i>>j&1) for j in range(n)]
    for i in range(1,N):
        v=i&-i
        up[i]=up[i-v]&pos[v.bit_length()-1]
        down[N-1-i]=down[N-1-i+v]&~pos[v.bit_length()-1]
    return tuple(up),tuple(down)
def terms(n,yes,no):
    # Keep extremal purchased points only. Minimal DNF and the dual rejection proof.
    up,down=cones(n)
    positive=[]
    negative=[]
    for x in range(1<<n):
        v=1<<x
        if yes&v and yes&down[x]==v:positive.append(x)
        if no&v and no&up[x]==v:negative.append(x)
    return positive,negative
def apply(program,x):
    accept=any(x&t==t for t in program['min'])
    reject=any(x|t==t for t in program['max'])
    if accept and reject:raise ValueError('overlap')
    return 1 if accept else 0 if reject else None
def compile_map(n,ys):
    x=sum(1<<i for i,b in enumerate(ys) if b)
    p,q=terms(n,x,((1<<(1<<n))-1)^x)
    return dict(n=n,min=p,max=q)
def check(program,receipts,require_total=True):
    n=program['n']
    if type(n)!=int or not 1<=n<=12:return False
    up,down=cones(n)
    seen=dict(receipts)
    if len(seen)!=len(receipts):return False
    if any(type(i)!=int or i<0 or i>=1<<n or type(b)!=int or b not in (0,1) for i,b in receipts):return False
    p=q=0
    for b,terms0 in [(1,program['min']),(0,program['max'])]:
        for i in terms0:
            if type(i)!=int or seen.get(i)!=b:return False
            if b:p|=up[i]
            else:q|=down[i]
    return not p&q and all((p if b else q)>>x&1 for x,b in receipts) and (not require_total or p|q==(1<<(1<<n))-1)
def valid(n,y):
    return all(not b or all(y[i|(1<<j)] for j in range(n)) for i,b in enumerate(y))
def learned_symmetries(n,y):
    classes=[]
    for j in range(n):
        for g in classes:
            a=(1<<j)|(1<<g[0])
            if all(y[x]==y[x^a] for x in range(1<<n) if (x&a).bit_count()==1):
                g.append(j);break
        else:classes.append([j])
    return classes
def run(n,buy,arm,seed,cap=None,prior=None):
    N=1<<n
    up,down=cones(n)
    yes=no=0
    full=(1<<N)-1
    seen={}
    stopped=False
    cap=N if cap is None else cap
    rng=random.Random(seed)
    def pay(x):
        nonlocal yes,no,stopped
        if x in seen:return seen[x]
        if len(seen)>=cap:return None
        b=buy(x)
        if type(b)!=int or b not in (0,1):raise ValueError('bad bit')
        seen[x]=b
        if b:yes|=up[x]
        else:no|=down[x]
        if yes&no:stopped=True
        return b
    if arm=='direct':
        for i in range(min(cap,N)):pay(i)
        return dict(log=list(seen.items()),op=None,checks=0,status='OBSERVED')
    perm=rng.sample(range(n),n)
    chain=[sum(1<<j for j in perm[:k]) for k in range(n+1)]
    predicted=None
    if arm in ('guided','transfer'):
        if prior!=None:
            predicted=next((j for j in range(n+1) if prior(j)),None)
        else:
            lo=-1;hi=n+1
            while hi-lo>1 and len(seen)<cap:
                j=(lo+hi)//2
                if pay(chain[j]):hi=j
                else:lo=j
            predicted=hi
    order=list(range(N));rng.shuffle(order)
    if predicted is not None:
        # Query the two layers that a candidate count rule predicts to be pivotal.
        order.sort(key=lambda i:abs(2*i.bit_count()-2*predicted+1))
    checks=len(seen)
    for x in order:
        if len(seen)>=cap or yes|no==full or stopped:break
        if (yes|no)>>x&1:continue
        pay(x)
    if stopped:return dict(log=list(seen.items()),op=None,checks=checks,status='CONFLICT')
    p,q=terms(n,yes,no)
    op=dict(n=n,min=p,max=q)
    complete=yes|no==full
    assert check(op,list(seen.items()),complete)
    return dict(log=list(seen.items()),op=op,checks=checks,status='CERTIFIED' if complete else 'PARTIAL')

