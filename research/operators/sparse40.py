"""Optional acceleration. Coarsely compact the live hypothesis columns by removing
bytes with zero support. Counts, tie ordering and all inference checks are unchanged.
Only this optional benchmark requires numpy."""
import numpy as np
from common35 import *
import algebra39 as alg
class Compact:
    def __init__(self,u):
        self.u=u
        self.nbytes=(alg.COUNT+7)//8
        self.initial=np.stack([np.frombuffer(col.to_bytes(self.nbytes,'little'),np.uint8) for col in u.patterns])
    def fit(self,key,ask,mandatory):
        paid=[]
        s=self.u.all
        hint=self.u.prior(tuple(sorted(key)))
        cols=self.u.patterns
        d=self.initial
        size=d.shape[1]
        def query(i):
            y=ask(i)
            if type(y)!=int or y not in (0,1):raise ValueError('reply')
            paid.append([i,y])
            return y
        for i in mandatory:
            if i not in [j for j,v in paid]:
                s=self.u.refine(s,i,query(i))
        while s:
            n=s.bit_count()
            if n<=1:break
            p=s&hint
            amount=p.bit_count()
            if size>128 and n<size*1.4:
                live=np.frombuffer(s.to_bytes(size,'little'),np.uint8)
                ix=np.flatnonzero(live)
                if len(ix)<size*.65:
                    hint=int.from_bytes(np.frombuffer(hint.to_bytes(size,'little'),np.uint8)[ix],'little')
                    s=int.from_bytes(live[ix],'little')
                    p=s&hint
                    d=np.ascontiguousarray(d[:,ix])
                    size=len(ix)
                    cols=[int.from_bytes(v,'little') for v in d]
            best=None
            for i,col in enumerate(cols):
                v=(s&col).bit_count()
                if v in (0,n):continue
                if amount:
                    w=v*amount+3*n*(p&col).bit_count()
                    score=min(w,4*n*amount-w)
                else:score=min(v,n-v)
                if not best or score>best[0]:best=(score,i)
            if best==None:break
            i=best[1]
            bit=query(i)
            s=s&cols[i] if bit else s&~cols[i]
        # Certify against the uncompressed universe. Even a broken compactor cannot authorize a claim.
        v=self.u.all
        for i,y in paid:v=self.u.refine(v,i,y)
        values=self.u.common(v)
        return paid,values
def run():
    u=alg.Universe()
    t=perf_counter()
    fast=Compact(u)
    init=perf_counter()-t
    records=[]
    raw=read('accept',load('accept')['log'])
    for item in raw:
        j=item['j'];y=item['truth']
        for arm in ('cold','hint'):
            r=item['trials'][arm]
            st=perf_counter()
            log,answers=fast.fit(r['card']['hints'],y.__getitem__,[0,63] if j%5==0 else [])
            secs=perf_counter()-st
            same(r['log'],log);same(y,answers)
            records.append([j,arm,secs])
        if j%24==23:print(j+1,flush=True)
    save('sparse',dict(code=code('sparse40.py'),init=init,records=records,source=load('accept')['log'],
                       seconds={a:sum(s for j,x,s in records if a==x) for a in ('cold','hint')},numpy=np.__version__))
    print(load('sparse')['seconds'])
if __name__=='__main__':
    assert __debug__
    run()

