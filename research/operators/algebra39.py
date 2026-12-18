"""Anonymous operator discovery under a composition contract.
No list of preferred three-input operations, identities or parameters. A prior
can rank purchases; it never removes a behavior from the proof universe."""
from common35 import *
from invention import compile_table,evaluate
from functools import lru_cache
K=6;N=1<<K
ALL=(1<<N)-1
SPLITS=tuple((p,tuple(i for i in range(K) if i not in p)) for p in combinations(range(K),3) if 0 in p)
PAIR=tuple(combinations(range(4),2))
def project(x,idx):return sum(((x>>j)&1)<<k for k,j in enumerate(idx))
def scatter(x,idx):return sum(((x>>k)&1)<<j for k,j in enumerate(idx))
@lru_cache(None)
def permutations_of(t):
    s=set()
    for p in permutations(range(3)):
        code=sum(((t>>project(j,p))&1)<<j for j in range(8))
        s.update((code,255^code))
    return tuple(sorted(s))
def canonical(t):return permutations_of(t)[0]
def representative(t):
    x=canonical(t)
    return compile_table(unpack(x,8))
def support(t,n=3):
    return [i for i in range(n) if any((t>>j^t>>(j^(1<<i)))&1 for j in range(1<<n))]
def factor(truth,A):
    """Find a binary-valued interface to a proposed block of inputs from actual
    contextual equality. A differing column is a witness that two rows cannot merge."""
    B=tuple(i for i in range(K) if i not in A)
    ua=[scatter(v,A) for v in range(1<<len(A))]
    vb=[scatter(v,B) for v in range(1<<len(B))]
    rows=[tuple(truth[i|j] for j in vb) for i in ua]
    if len(set(rows))!=2:return None
    local=[int(x!=rows[0]) for x in rows]
    diff=next(j for j in range(len(vb)) if len(set(r[j] for r in rows))>1)
    return dict(coords=A,bits=local,witness=vb[diff],code=index(local),dag=compile_table(local))
def mine(truth):
    candidates=[]
    for a,b in SPLITS:
        left=factor(truth,a)
        if left==None:continue
        right=factor(truth,b)
        if right==None:continue
        outer=[None]*4
        for i,y in enumerate(truth):
            key=left['bits'][project(i,a)]+2*right['bits'][project(i,b)]
            if outer[key] not in (None,y):raise ValueError('bad quotient')
            outer[key]=y
        candidate=dict(left=left,right=right,outer=compile_table(outer))
        assert all(run(candidate,i)==y for i,y in enumerate(truth))
        candidates.append(candidate)
    return candidates
def run(model,x):
    vals=[evaluate(model[key]['dag'],unpack(project(x,model[key]['coords']),3)) for key in ('left','right')]
    return evaluate(model['outer'],vals)
def harvest(truth):
    variants=mine(truth)
    # Only portable if all valid decompositions support that operation.
    common=None
    for v in variants:
        ops={canonical(v[k]['code']) for k in ('left','right') if len(support(v[k]['code']))==3}
        common=ops if common==None else common&ops
    return sorted(common or ())

BLOCK=128*256
COUNT=len(SPLITS)*len(PAIR)*BLOCK
class Universe:
    def __init__(self):
        self.all=(1<<COUNT)-1
        self.patterns=[]
        # A program address is split | pair | g | h. g(000)=0 breaks output-complement symmetry.
        # For h(j)=0 or 1 the corresponding pair entry is a two-bit column indexed by g(i).
        # All 256 h tables and all 128 normalized g tables participate in every split.
        low=(1<<256)-1
        hb=[sum(1<<h for h in range(256) if h>>j&1) for j in range(8)]
        fragments={}
        for i,j in product(range(8),repeat=2):
            byte=[]
            for u,v in PAIR:
                for g in range(128):
                    k=((g<<1)>>i)&1
                    y=(low^hb[j] if u>>k&1 else 0)|(hb[j] if v>>k&1 else 0)
                    byte.append(y.to_bytes(32,'little'))
            fragments[i,j]=b''.join(byte)
        for x in range(N):
            val=b''.join(fragments[project(x,a),project(x,b)] for a,b in SPLITS)
            self.patterns.append(int.from_bytes(val,'little'))
    @lru_cache(25)
    def prior(self,keys):
        if not keys:return 0
        options=set(q for t in keys for q in permutations_of(t))
        b=sum(1<<q for q in options)
        block=b''.join((b if (g<<1) in options else 0).to_bytes(32,'little') for g in range(128))
        return int.from_bytes(block*(len(SPLITS)*len(PAIR)),'little')
    def refine(self,s,i,v):
        p=self.patterns[i]
        return s&p if v else s&~p
    def truth_at(self,addr):
        h=addr%256;g=((addr//256)%128)<<1
        mix=PAIR[(addr//BLOCK)%6]
        a,b=SPLITS[addr//(6*BLOCK)]
        return [int((mix[h>>project(x,b)&1]>>(g>>project(x,a)&1))&1) for x in range(N)]
    def common(self,s):
        if not s:return [None]*N
        values=[]
        for m in self.patterns:
            r=s&m
            values.append(int(bool(r)) if not r or r==s else None)
        return values
    def validate(self,log,proposed):
        support=self.all
        seen=set()
        for i,y in log:
            if type(i)!=int or not 0<=i<64 or i in seen or type(y)!=int or y not in (0,1):return False
            seen.add(i);support=self.refine(support,i,y)
        return bool(support) and self.common(support)==list(proposed)
    def effective(self,s):
        return tuple((i,w) for i,p in enumerate(self.patterns) if (w:=(s&p).bit_count()) not in (0,s.bit_count()))
    def choose(self,live,preferred):
        total=live.bit_count()
        best=None
        amount=preferred.bit_count()
        for i,col in enumerate(self.patterns):
            n=(live&col).bit_count()
            if not n or n==total:continue
            if amount:
                # 3/4 weight on behavior hypotheses built from retained operations.
                v=(preferred&col).bit_count()
                w=n*amount+3*total*v
                score=min(w,4*total*amount-w)
            else:score=min(n,total-n)
            if not best or best[0]<score:best=score,i
        return best[1] if best else None
    def learn(self,read,keys=(),arm='hint',budget=64,seed=0):
        if type(budget)!=int or not 0<=budget<=64:raise ValueError('budget')
        cache=self.prior(tuple(sorted(keys)))
        live=cache if arm=='trust' and cache else self.all
        log=[]
        order=list(range(64))
        random.Random(seed).shuffle(order)
        while live and len(log)<budget:
            if arm=='shuffle':
                if None not in self.common(live):break
                i=order[len(log)]
            else:i=self.choose(live,live&cache if arm=='hint' else 0)
            if i==None:break
            y=read(i)
            if type(y)!=int or y not in (0,1):raise ValueError('invalid oracle')
            log.append([i,y])
            live=self.refine(live,i,y)
        ys=self.common(live)
        if not live:
            for i,y in log:ys[i]=y
        return dict(log=log,answers=ys,left=live.bit_count(),closed=bool(live) and None not in ys,allowWrite=False)

