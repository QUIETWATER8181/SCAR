"""Revised discovery. Reuse earlier contrasts, probe the alternative values in
every learned cell, and switch to exchangeable count-state descriptions if a
small local support cannot explain observations. No target truth is a training signal."""
from common35 import *
from invention import Stop,compile_table,evaluate,invoke
from discover35 import Meter
def design():
    return dict(code=code('refine35.py','discover35.py','invention.py','common35.py'),
                original=stamp(load('discover-data')),maxCalls=600,warn='after missing rare triggers and a coordinate. No hidden recipes consumed by the proposer. Additional count language and paired rotations introduced by designer.')
class Experiment(Meter):
    def __init__(self,p,read,seed):
        super().__init__(p,read)
        self.rng=random.Random(seed)
        self.vars={}
        self.cache={}
        self.contrasts=[]
        self.revisions=[]
        self.action=None
    def state(self,w):
        x=0
        for a in w:x=self.p['graph'][x][a]
        return x
    def trigger(self):
        # First eliminate histories where only the ordinary update is visible.
        # Use a balanced 3-level stratification for each column, then shuffle.
        groups=[]
        for _ in range(40):
            cols=[self.rng.sample(range(3),3) for _ in range(15)]
            groups.extend(zip(*cols))
        for v in groups:
            w=v[::-1]
            before=self.get(w)
            if before==None:continue
            st=self.state(w)
            pushed=(st,)+before[:4]
            if pushed==before:continue
            for a in self.rng.sample(range(3),3):
                after=self.get(w+(a,))
                if after==None:continue
                if after not in (pushed,before):raise Stop('unsupported')
                if bool(after==pushed)!=bool(self.p['normal'][st][a]):
                    self.action=a
                    for u in groups:
                        if u[::-1]+(a,) in self.log:self.bit(u)
                    return
        raise Stop('NO_TRIGGER')
    def bit(self,u):
        v=tuple(u)
        if v not in self.cache:
            value=self.check(v,self.action)
            if value!=None:self.cache[v]=value
            return value
        return self.cache[v]
    def cell(self,v):return index([v[i]==x for i,x in sorted(self.vars.items())])
    def point(self,j,n=15):
        v=self.rng.choices(range(3),k=n)
        for b,(i,x) in zip(unpack(j,len(self.vars)),sorted(self.vars.items())):
            v[i]=x if b else (x+self.rng.choice((1,2)))%3
        return tuple(v)
    def split(self,a,b):
        initial=(a,b)
        for _ in range(24):
            diff=[j for j in range(len(a)) if a[j]!=b[j]]
            if len(diff)<=1:break
            self.rng.shuffle(diff)
            m=list(a)
            for j in diff[:len(diff)//2]:m[j]=b[j]
            m=tuple(m)
            y=self.bit(m)
            if y==None:continue
            if y==self.cache[a]:a=m
            else:b=m
        if len(diff)!=1:raise Stop('unobservable')
        i=diff[0]
        if i in self.vars:raise Stop('split within bit')
        third=list(a);third[i]=3-a[i]-b[i];third=tuple(third)
        if self.bit(third)==None:raise Stop('third hidden')
        self.vars[i]=a[i] if self.cache[a]!=self.cache[third] else b[i]
        self.contrasts.append(dict(axis=i,value=self.vars[i],inputs=[a,b,third],returned=[self.cache[x] for x in (a,b,third)],calls=len(self.log)))
    def local(self):
        while True:
            cells={}
            mismatch=None
            for v,y in self.cache.items():
                k=self.cell(v)
                if k in cells and self.cache[cells[k]]!=y:
                    mismatch=(v,cells[k]);break
                cells[k]=v
            if not mismatch:
                for j in range(1<<len(self.vars)):
                    if j not in cells:
                        for _ in range(6):
                            v=self.point(j)
                            if self.bit(v)!=None:cells[j]=v;break
                        if j not in cells:raise Stop('cell')
                # For an omitted single coordinate this scan tests all three symbols
                # inside the cell. It is not complete for arbitrary joint exceptions.
                for j,u in list(cells.items()):
                    for sign in (1,2):
                        v=tuple((x+sign)%3 if i not in self.vars else x for i,x in enumerate(u))
                        y=self.bit(v)
                        if y!=None and y!=self.cache[u]:
                            mismatch=u,v
                            break
                    if mismatch:break
            if not mismatch:
                for j in range(max(18,1<<len(self.vars))):
                    k=j%len(cells)
                    v=self.point(k)
                    y=self.bit(v)
                    if y!=None and y!=self.cache[cells[k]]:
                        mismatch=v,cells[k];break
            if not mismatch:
                tab=[self.cache[cells[j]] for j in range(len(cells))]
                return dict(type='local',vars=sorted(self.vars.items()),program=compile_table(tab),table=tab)
            if len(self.vars)==6:raise Stop('depth')
            self.split(*mismatch)
    def scan_counts(self):
        # Search for the shortest reusable finite update on an unordered bag of
        # repeated symbols plus a single position. No particular modulus is given.
        # Use a generic two-row table for each possible number of count states.
        for _ in range(36):
            self.bit(tuple(self.rng.choices(range(3),k=15)))
        def solutions():
            for size in range(1,9):
                viable=[]
                for i,x,z in product(range(15),range(3),range(3)):
                    values=[None]*(2*size)
                    for v,y in self.cache.items():
                        k=(v[i]==x)*size+v.count(z)%size
                        if values[k] not in (None,y):break
                        values[k]=y
                    else:viable.append(dict(type='cycle',axis=i,key=x,symbol=z,size=size,table=values))
                if viable:return viable
            return []
        for _ in range(55):
            viable=solutions()
            if not viable:raise Stop('count incompatible')
            if len(viable)==1 and None not in viable[0]['table']:return viable[0]
            best=-1;chosen=None
            rng=self.rng
            for _ in range(100):
                n=rng.randint(0,15)
                v=[rng.choice([1,2]) if i>=n else 0 for i in range(15)]
                rng.shuffle(v)
                offset=rng.randrange(3)
                v=tuple((a+offset)%3 for a in v)
                if v in self.cache:continue
                hist=Counter(fire(c,v) for c in viable)
                gain=2*min(hist[1],hist[0])+hist[None]
                if gain>best:chosen=v;best=gain
            if chosen is None:break
            self.bit(chosen)
        raise Stop('ambiguous count')
    def locate(self,model):
        start=max([8]+[j+2 for j,x in model['vars']]) if model['type']=='local' else max(8,model['axis']+2)
        for t in range(start,17):
            for _ in range(500):
                if model['type']=='local':
                    j=self.rng.choice([i for i,b in enumerate(model['table']) if b])
                    v=self.point(j,t-1)
                else:
                    v=tuple(self.rng.choices(range(3),k=t-1))
                    if fire(model,v)!=1:continue
                hit=self.check(v,self.action)
                if hit!=None:break
            else:raise Stop('onset hidden')
            if hit:return t
        raise Stop('onset missing')
    def consistent(self,r):
        return all(tuple(replay(self.p,w,r))==y for w,y in self.log.items())
    def run(self):
        try:
            self.trigger()
            try:
                rel=self.local()
                r=dict(action=self.action,onset=self.locate(rel),rel=rel)
                if not self.consistent(r):raise Stop('prior mismatch')
            except Stop as why:
                if str(why)=='budget':raise
                self.revisions.append(dict(reason=str(why),calls=len(self.log),fromModel='local',to='cycle'))
                rel=self.scan_counts()
                r=dict(action=self.action,onset=self.locate(rel),rel=rel)
                if not self.consistent(r):raise Stop('unfit')
            commit=stamp(r)
            for j in range(40):
                w=tuple(self.rng.choices(range(3),k=self.rng.randint(8,16)))
                y=self.get(w)
                if y!=None and tuple(replay(self.p,w,r))!=y:raise Stop('audit mismatch')
            same(commit,stamp(r))
            status='CANDIDATE'
        except Stop as why:r=None;status=str(why)
        return dict(status=status,rule=r,changes=self.revisions,log=list(self.log.items()),paid=sum(len(w)+5 for w in self.log),
            contrasts=self.contrasts,calls=len(self.log),allowWrite=False)
def fire(model,v):
    if model['type']=='local':return invoke(model,v)
    k=int(v[model['axis']]==model['key'])*model['size']+v.count(model['symbol'])%model['size']
    return model['table'][k]
def replay(p,w,r):
    state=0
    memo=[]
    for i,a in enumerate(w):
        hit=a==r['action'] and i+1>=r['onset'] and fire(r['rel'],tuple(w[:i][::-1]))
        if bool(p['normal'][state][a])!=bool(hit):memo.append(state)
        state=p['graph'][state][a]
    return memo[-5:][::-1]
def output(p,w,r):
    if not r:return [None]*5
    y=replay(p,w,r)
    x=0
    for a in w:x=p['graph'][x][a]
    return [p['labels'][v] for v in (y+[y[-1] if y else x]*5)[:5]]

