"""Learn an anonymous binary-valued relation from categorical interventions.
Only observable input positions and an optional decision oracle. No named target operations.
A reusable operation is a reduced acyclic graph of tests with literal leaves."""
from common35 import *
class Stop(Exception):pass
def evaluate(program,v):
    i=program['root']
    if len(v)!=program['arity'] or any(type(x)!=int or x not in (0,1) for x in v):raise ValueError('bits')
    while i>=2:
        x,a,b=program['nodes'][i-2]
        i=(a,b)[v[x]]
    return i
def compile_table(vals):
    """Canonical within an order. Try all orders for up to six inputs, then share identical tails."""
    n=(len(vals)-1).bit_length()
    if len(vals)!=2**n or n>12 or not all(type(x)==int and x in (0,1) for x in vals):raise ValueError('table')
    def attempt(order):
        nodes=[]
        ids={}
        def sub(j,off):
            if j==n:return vals[off]
            i=order[j]
            a=sub(j+1,off);b=sub(j+1,off+(1<<i))
            if a==b:return a
            key=(i,a,b)
            if key not in ids:
                ids[key]=len(nodes)+2
                nodes.append(key)
            return ids[key]
        root=sub(0,0)
        return dict(arity=n,nodes=nodes,root=root)
    tests=permutations(range(n)) if n<=6 else [tuple(range(n))]
    op=min((attempt(o) for o in tests),key=lambda p:len(p['nodes']))
    assert all(evaluate(op,unpack(i,n))==v for i,v in enumerate(vals))
    return op
def shortest_signature(tab):
    n=(len(tab)-1).bit_length()
    if n>5:return tuple(tab)
    return min(tuple(tab[index([x[k] for k in order])] for x in (unpack(i,n) for i in range(1<<n))) for order in permutations(range(n)))
def active(cols,ask,rng,*,max_depth=6,patience=40):
    """Find influential coordinates by bisecting disagreements within a cell.
    A ternary input is projected to a bit only with a one-coordinate witness,
    and is then challenged using alternate members of that class."""
    vars={}
    examples=[]
    cache={}
    report=[]
    def get(v):
        v=tuple(v)
        if v not in cache:
            val=ask(v)
            if val not in (0,1,None):raise ValueError('observation')
            cache[v]=val
            if val!=None:examples.append(v)
        return cache[v]
    def restrict(v):return tuple(int(v[i]==x) for i,x in sorted(vars.items()))
    def point(z):
        w=[rng.randrange(3) for _ in range(cols)]
        for b,(i,x) in zip(z,sorted(vars.items())):
            w[i]=x if b else rng.choice([u for u in range(3) if u!=x])
        return tuple(w)
    def conflict():
        seen={}
        for x in examples:
            k=restrict(x)
            if k in seen and cache[seen[k]]!=cache[x]:return seen[k],x
            seen[k]=x
        return None
    def split(a,b):
        # The two chosen histories agree on all previously selected bits.
        for _ in range(30):
            diff=[i for i in range(cols) if a[i]!=b[i]]
            if len(diff)<=1:break
            rng.shuffle(diff)
            mid=list(a)
            for j in diff[:len(diff)//2]:mid[j]=b[j]
            mid=tuple(mid)
            value=get(mid)
            if value==None:continue
            if value==cache[a]:a=mid
            else:b=mid
        if len(diff)!=1:raise Stop('unobservable contrast')
        i=diff[0]
        if i in vars:raise Stop('unsupported ternary split')
        c=list(a);c[i]=3-a[i]-b[i];c=tuple(c)
        if get(c)==None:raise Stop('hidden third outcome')
        x=a[i] if cache[c]==cache[b] else b[i]
        vars[i]=x
        report.append(dict(axis=i,value=x,contrast=[a,b,c],signals=[cache[a],cache[b],cache[c]],seen=len(cache)))
    for depth in range(max_depth+1):
        if not conflict():
            for z in bits(len(vars)):
                if not any(restrict(v)==z for v in examples):
                    for _ in range(10):
                        if get(point(z))!=None:break
        if not conflict():
            for j in range(patience):
                z=unpack(j%(1<<len(vars)),len(vars))
                get(point(z))
                if conflict():break
        mismatch=conflict()
        if not mismatch:break
        if depth==max_depth:raise Stop('depth')
        split(*mismatch)
    table=[None]*(1<<len(vars))
    for v in examples:table[index(restrict(v))]=cache[v]
    if None in table:raise Stop('missing context')
    program=compile_table(table)
    return dict(vars=sorted(vars.items()),table=table,program=program,contrasts=report,observations=len(cache))
def invoke(model,v):
    return evaluate(model['program'],tuple(int(v[i]==q) for i,q in model['vars']))
def symmetric(tab):
    cells=defaultdict(set)
    for i,y in enumerate(tab):cells[i.bit_count()].add(y)
    if any(len(s)>1 for s in cells.values()):return None
    return [next(iter(cells[j])) for j in range(len(cells))]
def names(d):
    return [i for i in range(d['arity']) if any(x[0]==i for x in d['nodes'])]

