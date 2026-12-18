"""Bounded extrapolation from a finite operator. The engine knows only an alphabet of bits,
the legal lengths, and requested query replies. A compact expression is never an authorization."""
from common35 import *
def cells(N):return [(p,n-p) for n in range(1,N+1) for p in range(n+1)]
def cell(w):return (sum(w),len(w)-sum(w))
def predict(rule,x):
    kind,a,b,c=rule[:4]
    u,v=x
    z=a*u+b*v
    if kind=='plane':return int(z+c>=0)
    if kind=='ring':return rule[4]>>(z%c)&1
    raise ValueError('unknown expression')
def cost(t):return (abs(t[1])+abs(t[2])+abs(t[3])+(0 if t[0]=='plane' else len(bin(t[4]))),len(t),t)
@lru_cache(None)
def library(N):
    # Coalesce programs by their entire vector up to the declared use horizon.
    points=cells(N)
    programs=[('plane',a,b,c) for a,b in product(range(-4,5),repeat=2) for c in range(-6,7)]
    for m in range(2,7):
        for a,b in product(range(m),repeat=2):
            if math.gcd(a,b,m)!=1:continue
            programs.extend(('ring',a,b,m,u) for u in range(1,2**m-1))
    table={}
    for rule in sorted(programs,key=cost):
        behavior=tuple(predict(rule,c) for c in points)
        table.setdefault(behavior,rule)
    return tuple(table.values())
def consistent(rows):
    by={}
    for w,x in rows:
        key=cell(w)
        if key in by and by[key]!=x:return False
        by[key]=x
    return True
def filter_live(live,w,y):
    if y not in (0,1):raise ValueError('invalid label')
    return [r for r in live if predict(r,cell(w))==y]
def learn(read,seed,N=20,train=8,budget=24,method='active',initial=None):
    rng=random.Random(seed)
    seen={}
    live=list(library(N))
    def buy(w):
        nonlocal live
        w=tuple(w)
        if w in seen:raise ValueError('duplicate')
        y=read(w)
        before=len(live)
        live=filter_live(live,w,y)
        seen[w]=[y,before,len(live)]
    for w in bits(3):buy(w)
    at3=len(live)
    while len(seen)<budget and len(live)>1 and method!='shortest':
        choices=[]
        for p,z in cells(train):
            w=(1,)*p+(0,)*z
            if w in seen:continue
            n=sum(predict(r,(p,z)) for r in live)
            if n and n<len(live):choices.append((n*(len(live)-n),-len(w),w))
        if not choices:break
        w=max(choices)[-1] if method=='active' else rng.choice(choices)[-1]
        buy(w)
    frozen=live[0] if live else None
    return dict(trace=[[w,*v] for w,v in seen.items()],at3=at3,size=len(live),choice=frozen,options=live,
         symmetric=consistent([(w,z[0]) for w,z in seen.items()]),allowWrite=False)
def apply(live,w):
    if not live:return None
    value=predict(live[0],cell(w))
    return value if all(predict(x,cell(w))==value for x in live[1:]) else None

