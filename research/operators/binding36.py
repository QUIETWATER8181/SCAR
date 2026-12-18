"""Compile a discovered graph directly over the archived bitset query engine.
Only the graph travels between domains; thresholds, action identities and lag indices do not."""
from common35 import *
import compose34 as old
from invention import evaluate,symmetric
import challenge35 as lab
from collections import Counter
def archive():
    records=read('challenge',load('challenge')['log'])
    op=old.vote(json.loads((PREV/'evidence/history-input.json').read_bytes())['archive'])
    core=tuple(old.apply(op,old.apply(op,*unpack(i,3)[:2]),unpack(i,3)[2]) for i in range(8))
    library={}
    for h in ['ppt','ink']:
        votes=Counter()
        entries={}
        for t,source,i,r in records:
            if t!='prior' or source!=h or r['status']!='CANDIDATE':continue
            m=r['rule']['rel']
            if m['type']!='local' or len(m['vars'])!=3:continue
            v=tuple(m['table'])
            if v==core or not symmetric(v):continue
            votes[v]+=1;entries[v]=m['program']
        winner=max(votes,key=votes.get)
        assert votes[winner]>=3
        library[h]=dict(votes=votes[winner],program=entries[winner],table=winner)
    return dict(op=op,old=core,library=library)
def apply_program(p,mask,args):
    stack=[0,mask]
    for axis,a,b in p['nodes']:stack.append((stack[a]&~args[axis])|(stack[b]&args[axis]))
    return stack[p['root']]&mask
class Plus:
    def __init__(self,base,program,only=False):
        self.program=program;self.base=base;self.only=only
        self.start=base.bounds[2]
        self.size=base.bounds[3]-self.start
        self.M=(1<<self.size)-1
        self.N=0 if only else base.bounds[-1]
        self.all=(0 if only else base.all)|(self.M<<self.N)
        self.core=self.all
        self.extra=self.depth3=self.depth4=0;self.mask=[self.all]*4
        self.maps={k:(v>>self.start)&self.M for k,v in base.cols.items() if k[0]=='time' or k[0]=='arg' and k[1]<3}
    def flip(self,w):
        if len(w)<8:return 0
        args=[0]*3
        for i,u in enumerate(w[-2::-1],1):
            for j in range(3):args[j]|=self.maps.get(('arg',j,i,u),0)
        start=0
        for t in range(8,len(w)+1):start|=self.maps['time',w[-1],t]
        add=apply_program(self.program,self.M,args)&start
        return add if self.only else self.base.flip(w)|(add<<self.N)
    def reason(self,m):
        return ([0,0,0,0] if self.only else self.base.reason(m))+[(m>>self.N).bit_count()]
class Target(old.Model):
    def __init__(self,p,language):
        # Goal-only query policies in this experiment use no surrogate menu. 
        super().__init__(p,language)
def make_fresh(rng,tag,h,prior):
    ts=[]
    while len(ts)<12:
        w=rng.choices(range(3),k=rng.randint(12,16))
        if w not in ts and w not in prior['targets']:ts.append(w)
    p=dict(prior,targets=ts)
    cases=[]
    ref=[lab.ref.labels(h,p,w,None) for w in ts]
    for group in ('learnable','old','unseen','needle'):
        seen=set()
        for _ in range(10000):
            w=rng.choice(ts)
            t=rng.randint(len(w)-2,len(w))
            lags=sorted(rng.sample(range(1,t),3))
            q=dict(onset=rng.randint(max(8,lags[-1]+1),t),action=w[t-1],mode='anon',
                   conditions=[[v,rng.randrange(3)] for v in lags])
            if group=='learnable':q['table']=[int(j.bit_count()>=2) for j in range(8)]
            if group=='old':q['mode']='fold3'
            if group=='unseen':q['table']=[int(j.bit_count()==1) for j in range(8)]
            if group=='needle':q.update(mode='needle',tail=w,onset=t)
            y=[lab.outputs(h,p,v,q) for v in ts]
            if stamp(y) in seen or sum(b!=c for s,z in zip(y,ref) for b,c in zip(s,z))<(1 if group=='needle' else 3):continue
            seen.add(stamp(y))
            cases.append(dict(id=len(cases),domain=h,group=group,recipe=q,truth=y))
            if len(seen)==16:break
        assert len(seen)==16
    return p,cases
def design():
    return dict(code=code('binding36.py','compose34.py','common34.py','common35.py','invention.py','challenge35.py'),
       arms=['old','add','replace','direct'],cap=180,library=stamp(load('library')),
       score='same goal-only selector and smoothing policy, only operator column changes. Replace deliberately excludes legacy rules. Direct baseline cheapest first. Post-hoc transfer on 100 plus 128 fresh tasks.')
def prepare():
    if not (OUT/'library.json').exists():seal('library',archive())
    seal('binding-plan',design())
    if (OUT/'binding-input.json').exists():return
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    prior=load('discover-data')['prior']
    fresh=dict(public={},cases=[])
    for h in ['ink','ppt']:
        p,cs=make_fresh(rng,'new',h,prior['public'][h])
        fresh['public'][h]=p;fresh['cases']+=cs
    seal('binding-input',dict(prior=prior,fresh=fresh,seed=seed,design=stamp(design())))
def simulate(data):
    ar=load('library')
    base=old.Language(ar['op'])
    logs=[]
    st=perf_counter()
    for k,h in product(('prior','fresh'),('ppt','ink')):
        p=data[k]['public'][h]
        program=ar['library']['ink' if h=='ppt' else 'ppt']['program']
        for arm in ('old','add','replace','direct'):
            m=Target(p,base if arm in ('old','direct') else Plus(base,program,arm=='replace'))
            for c in data[k]['cases']:
                if c['domain']!=h:continue
                z=m.solve(lambda w:lab.oracle(h,w,c['recipe']),'direct' if arm=='direct' else 'goal',180)
                logs.append([k,h,c['id'],arm,z])
            print(k,h,arm,round(perf_counter()-st,1),flush=True)
            del m
    return logs
def score(data,logs):
    idx={(k,r['domain'],r['id']):r for k in ['prior','fresh'] for r in data[k]['cases']}
    orig={(k,h,i):z['answers'] for k,h,i,a,z in logs if a=='old'}
    agg=defaultdict(Counter)
    seen=set()
    for k,h,i,a,r in logs:
        assert (k,h,i,a) not in seen
        seen.add((k,h,i,a))
        c=idx[k,h,i]
        if k=='prior':same(c['before'],orig[k,h,i])
        assert r['paid' if 'paid' in r else 'spent']==sum(len(w)+5 for w,y,n in r['log'])<=180
        assert not r['allowWrite']
        for w,y,n in r['log']:
            assert list(y)==lab.oracle(h,w,c['recipe'])
        t=Counter(runs=1,spent=r['spent'],direct=5*len(r['checked']),right=0,wrong=0,wait=0,oldWrong=0,
                  correctByProbe=0,correctByRule=0,lost=0,remaining=0,newErrors=0,complete=0)
        for j,(row,gold,pr) in enumerate(zip(r['answers'],c['truth'],orig[k,h,i],strict=True)):
            if j in r['checked']:assert list(row)==gold
            for x,y,b in zip(row,gold,pr,strict=True):
                t['wait' if x==None else 'right' if x==y else 'wrong']+=1
                if b not in (None,y):
                    t['oldWrong']+=1
                    t['lost' if x==None else 'remaining' if x!=y else 'correctByProbe' if j in r['checked'] else 'correctByRule']+=1
                elif x not in (None,y):t['newErrors']+=1
        t['loss']=t['spent']+40*t['wrong']+6*t['wait']
        t['complete']=int(t['right']==60)
        for key in (k,k+'-'+c['group'],k+'-'+h):agg[key,a].update(t)
    assert len(seen)==4*len(idx)
    return {k:{a:dict(agg[k,a]) for a in ('old','add','replace','direct')} for k in sorted({k for k,a in agg})}
def run():
    d=load('binding-input')
    same(d['design'],stamp(design()))
    logs=simulate(d)
    h=write('binding',logs)
    s=score(d,logs)
    save('binding',dict(log=h,source=stamp(d),scores=s))
    for k in ['prior-majority','fresh-learnable','fresh-old','fresh-unseen','fresh-needle','fresh']:
        print(k,[(a,c['right'],c['wrong'],c['wait'],c['loss']) for a,c in s[k].items()])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:run()

