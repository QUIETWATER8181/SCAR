"""Grammar refinement from previous identified programs. No target mechanism names in this file.
Test primitives are anonymous equality-to-symbol and cyclic count states. The frequently
recovered binary operator is treated as a candidate reusable instruction, never as authority."""
from common34 import *
from itertools import islice
from bisect import bisect_right

def bitcount(x):return x.bit_count()
def first(x):return (x&-x).bit_length()-1
def binary(g):
    return g&3!=g>>2 and g&5!=(g>>1)&5
GATES=tuple(g for g in range(16) if binary(g))
def apply(g,x,y):
    return (g>>(2*int(x)+int(y)))&1
def vote(rows):
    support=Counter(r[-1] for r in rows if r and r[-1] in GATES)
    return min(support,key=lambda k:(-support[k],k))
def table(g,a,b):
    return ((~a&~b if g&1 else 0)|(~a&b if g&2 else 0)|(a&~b if g&4 else 0)|(a&b if g&8 else 0))
def families():
    # A rule has a first eligible time, an action, and an expression.
    yield 0,0,0,(),0,0
    for a,t in product(range(3),range(8,17)):
        yield 0,a,t,(),0,15
        for i,u,g in product(range(1,t),range(3),(3,12)):yield 0,a,t,((i,u),),0,g
        for (i,j),u,v,g in product(combinations(range(1,t),2),range(3),range(3),GATES):
            yield 0,a,t,((i,u),(j,v)),0,g
    for a,t in product(range(3),range(8,17)):
        for i,u,z,k in product(range(1,t),range(3),range(3),range(2,5)):
            for r,g in product(range(k),GATES):
                yield 1,a,t,((i,u),),(z,k,r),g
    for d in (3,4):
        for a,t in product(range(3),range(8,17)):
            for ij in combinations(range(1,t),d):
                for syms in product(range(3),repeat=d):
                    yield d-1,a,t,tuple(zip(ij,syms)),0,-1

@lru_cache(None)
def compile_columns():
    import math
    count=1+sum(3*(1+6*i+90*math.comb(i,2)+810*i+27*math.comb(i,3)+81*math.comb(i,4)) for i in range(7,16))
    width=(count+7)//8
    cols=defaultdict(lambda:bytearray(width))
    idx=[]
    for n,(fam,a,t,xs,extra,g) in enumerate(families()):
        if len(idx)<=fam:idx.append(n)
        b=n//8;m=1<<(n%8)
        if not t:continue
        cols['time',a,t][b]|=m
        for pos,(gap,v) in enumerate(xs):cols['arg',pos,gap,v][b]|=m
        if extra:cols['count',extra][b]|=m
        if g>=0:
            for k in range(4):
                if g>>k&1:cols['gate',k][b]|=m
    assert n+1==count
    idx.append(count)
    return {k:int.from_bytes(v,'little') for k,v in cols.items()},idx

class Language:
    def __init__(self,operator):
        self.op=operator
        self.cols,self.bounds=compile_columns()
        self.mask=[(1<<n)-1 for n in self.bounds[1:]]
        self.all=self.mask[-1]
        self.core=self.mask[0]
        self.extra=self.mask[1]^self.core
        self.depth3=self.mask[2]^self.mask[1]
        self.depth4=self.all^self.mask[2]
    def flip(self,w):
        if len(w)<8:return 0
        c=self.cols
        args=[0,0,0,0]
        for i,u in enumerate(w[-2::-1],1):
            for j in range(4):args[j]|=c.get(('arg',j,i,u),0)
        for z in range(3):
            n=w[:-1].count(z)
            for k in range(2,5):args[1]|=c['count',(z,k,n%k)]
        a,b,d,e=args
        gate=(~a&~b&c['gate',0])|(~a&b&c['gate',1])|(a&~b&c['gate',2])|(a&b&c['gate',3])
        third=table(self.op,table(self.op,a,b),d)
        fourth=table(self.op,third,e)
        start=0
        for s in range(8,len(w)+1):start|=c['time',w[-1],s]
        return start&(gate|(third&self.depth3)|(fourth&self.depth4))
    def reason(self,live):
        return [(live&x).bit_count() for x in (self.core,self.extra,self.depth3,self.depth4)]

def menus(targets):
    rng=random.Random(SEED+182)
    probes=set()
    # Combine a continuation with a changed final action and independent contrast histories.
    for w in targets:
        for a in range(3):probes.add(w[:-1]+(a,))
    for i in range(24):probes.add(tuple(rng.choices(range(3),k=rng.choice((12,14,15,16,16)))))
    return canonical(probes-set(targets))

class Model:
    def __init__(self,public,lang):
        self.public=public
        self.lang=lang
        self.ts=tuple(map(tuple,public['targets']))
        self.probes=menus(self.ts)
        self.pred={}
        self.cols=[]
        self.cache={}
        for w in self.ts:
            col=[defaultdict(int) for j in range(5)]
            for seq,b in self.project(w).items():
                for u,v in zip(col,self.show(w,seq)):u[v]|=b
            self.cols.append(col)
    def path(self,w):
        v=[0]
        for a in w:v.append(self.public['graph'][v[-1]][a])
        return v
    def show(self,w,y):
        ending=y[-1] if y else self.path(w)[-1]
        return tuple(self.public['labels'][v] for v in (tuple(y)+(ending,)*5)[:5])
    def project(self,w):
        if w in self.pred:return self.pred[w]
        path=self.path(w)
        cur={():self.lang.all}
        for i,x in enumerate(w):
            m=self.lang.flip(w[:i+1])
            if self.public['normal'][path[i]][x]:m=self.lang.all^m
            nxt=defaultdict(int)
            for seq,y in cur.items():
                b=y&m
                if b:nxt[(path[i],)+seq[:4]]|=b
                if b!=y:nxt[seq]|=b^y
            cur=dict(nxt)
        self.pred[w]=cur
        return cur
    def claims(self,s):
        if not s:return [(None,)*5 for _ in self.ts]
        return [tuple(next((v for v,m in col.items() if m&s==s),None) for col in row) for row in self.cols]
    def split(self,s,b,target):
        # Memoize small keys only. No label is used for scoring a query.
        key=(sha(s.to_bytes((s.bit_length()+7)//8,'little')),min(b,21),target)
        if key in self.cache:return self.cache[key]
        n=s.bit_count()
        best=None
        for w in self.ts if target else self.probes:
            cost=len(w)+5
            if cost>b:continue
            gain=n*n-sum((s&m).bit_count()**2 for m in self.project(w).values())
            if gain and (not best or gain*best[1]>cost*best[0]):best=gain,cost,w
        r=best[2] if best else None
        self.cache[key]=r
        return r
    def solve(self,read,arm,budget=180):
        L=self.lang
        left=budget
        live=L.all
        used={}
        log=[]
        changes=[]
        levels={'base':[L.core],'cycle':[L.core|L.extra],'recursive':[L.all^L.extra],
                'wide':[L.all],'goal':[L.all],'direct':[L.core],'evolve':[L.core,L.mask[1],L.mask[2],L.all],
                'mixed':[L.core,L.mask[1],L.mask[2],L.all]}
        queue=levels[arm][:]
        layer=queue.pop(0)
        while True:
            s=live&layer
            ans=self.claims(s) if arm!='direct' else self.claims(0)
            remaining=[j for j,row in enumerate(ans) if j not in used and None in row and len(self.ts[j])+5<=left]
            finished=all(None not in row for row in ans)
            # If the current grammar has been falsified or now claims unanimity, challenge it.
            if queue and (not s or finished or left<45):
                layer=queue.pop(0)
                next_a=self.claims(live&layer)
                changes.append([len(log),bool(s),finished,sum(u!=None and u!=v for a,b in zip(ans,next_a) for u,v in zip(a,b))])
                continue
            if finished or left<13:break
            w=None
            wants=arm=='goal' or (arm=='mixed' and left<=90)
            if s and arm!='direct':w=self.split(s,left,wants)
            if not w and remaining and arm in ('direct','goal','mixed'):
                w=self.ts[max(remaining,key=lambda j:(ans[j].count(None)/(len(self.ts[j])+5),-j))]
            if w is None:
                if queue:
                    layer=queue.pop(0)
                    continue
                break
            assert w not in [x[0] for x in log] and left>=len(w)+5
            y=tuple(read(w))
            left-=len(w)+5
            if w in self.ts:used[self.ts.index(w)]=self.show(w,y)
            if arm!='direct':live&=self.project(w).get(y,0)
            log.append([w,y,L.reason(live)])
        s=live&layer if arm!='direct' else 0
        rows=[used.get(j,row) for j,row in enumerate(self.claims(s))]
        return dict(log=log,expanded=changes,answers=rows,spent=budget-left,checked=sorted(used),survivors=L.reason(s),allowWrite=False)

