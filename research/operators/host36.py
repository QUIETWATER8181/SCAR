from common35 import *
import subprocess
import arity36 as search
TASKS=[('export',0),('notes',0),('publish',0),('stage',0),('rhythm',0),('wreck',-1),
 ('boss',2),('boss',3),('boss',4),('boss',5),('combo',100),
 ('combo',2),('combo',4),('combo',8),('wreck',3),('wreck',11)]
class Node:
    def __enter__(self):
        self.p=subprocess.Popen(['node','--disable-warning=ExperimentalWarning',str(ROOT/'real36.mjs')],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.meta=self.get(op='meta')
        return self
    def get(self,**kw):
        self.p.stdin.write(wire(kw)+b'\n');self.p.stdin.flush()
        line=self.p.stdout.readline()
        if not line:raise RuntimeError('host closed')
        return json.loads(line)
    def ask(self,task,words):
        return self.get(op='read',task=task,rows=words)
    def __exit__(self,*args):
        self.p.stdin.close()
        if self.p.wait(timeout=15):raise RuntimeError('host exit')
def design():
    return dict(code=code('arity36.py','host36.py','real36.mjs','common35.py'),tasks=TASKS,
        method='n=3 exact behavior; active queries among n<=8; published horizon n<=20. Challenge via boundary sweeps among n=16..20. Same cost non-directed random control. Audit only vetoes, no refitting.',
        evaluation='every vector length 9 and 10 plus 384 fresh long and sparse cases; all purchased inputs excluded for all comparisons. No real documents.',
        families='positions 0..10 symmetric in the synthetic fixtures, remainder include duplicate identities and position-dependent contact')
def prepare():
    seal('host-plan',design())
    if not (OUT/'host-seed.json').exists():seal('host-seed',dict(seed=secrets.token_hex(16),plan=stamp(design())))
def sample(rng,n):
    p=rng.randint(0,n)
    return tuple(rng.sample([1]*p+[0]*(n-p),n))
def challenge(r,seed):
    if not r:return []
    rng=random.Random(seed)
    menu=[]
    for n in (20,19,18,17,16):
        transitions=[i for i in range(1,n+1) if search.predict(r,(i,n-i))!=search.predict(r,(i-1,n-i+1))]
        for p in transitions:
            for j in range(n):
                w=[0]*n
                for v in range(max(0,p-1)):w[v]=1
                w[j]=1
                menu.append(tuple(w))
    menu=list(dict.fromkeys(menu))[:24]
    while len(menu)<24:
        w=sample(rng,rng.randrange(16,21))
        if w not in menu:menu.append(w)
    return menu
def randoms(seed,n):
    rng=random.Random(seed)
    out=set()
    while len(out)<n:out.add(sample(rng,rng.randint(16,20)))
    return sorted(out)
def tests(seed):
    rng=random.Random(seed)
    out=set()
    while len(out)<384:out.add(sample(rng,rng.randint(11,15)))
    return list(bits(9))+list(bits(10))+sorted(out)
def acquire(seed):
    rows=[]
    with Node() as node:
        for i,k in enumerate(TASKS):
            cache={}
            def get(w):
                if w not in cache:cache[w]=node.ask(k,[w])[0]
                return cache[w]
            s=seed+str(i)
            z={mode:search.learn(get,s,method=mode) for mode in ('shortest','active','random')}
            p=z['active']['choice']
            audit=challenge(p,s)
            rnd=randoms(s,len(audit))
            for w in audit+rnd:get(w)
            ts=tests(s)
            assert not set(cache)&set(ts)
            gold=node.ask(k,ts)
            rows.append(dict(id=i,holds=gold,cache=list(cache.items()),proposals=z))
        return rows,node.meta
def score(seed,logs):
    results=[]
    sums=defaultdict(Counter)
    for i,d in enumerate(logs):
        assert d['id']==i
        s=seed+str(i)
        cache={tuple(w):v for w,v in d['cache']}
        z=d['proposals']
        for mode in z:same(z[mode],search.learn(cache.__getitem__,s,method=mode))
        p=z['active']['choice']
        aud=challenge(p,s)
        rand=randoms(s,len(aud))
        compare=lambda ws:sum(search.predict(p,search.cell(w))!=cache[w] for w in ws)
        hits={k:compare(ws) for k,ws in [('edge',aud),('ordinary',rand)]}
        ts=tests(s)
        out={}
        for mode in ('shortest','active','random','edge','ordinary','agreement'):
            parent=z.get(mode,z['active'])
            deny=hits.get(mode,0)>0 or parent['choice']==None
            c=Counter(tasks=len(ts),right=0,wrong=0,wait=0,calls=len(parent['trace'])+(len(aud) if mode in hits else 0),rejected=int(deny))
            for w,v in zip(ts,d['holds'],strict=True):
                g=None if deny else search.apply(parent['options'],w) if mode=='agreement' else search.predict(parent['choice'],search.cell(w))
                c['wait' if g==None else 'right' if g==v else 'wrong']+=1
            out[mode]=dict(c)
            for scope in ['all','in' if i<11 else 'out']:sums[scope,mode].update(c)
        results.append(dict(task=TASKS[i],chosen=p,at3=z['active']['at3'],survivors=z['active']['size'],hits=hits,scores=out))
    return dict(bytask=results,summary={k:{m:dict(sums[k,m]) for m in out} for k in ('in','out','all')})
def run():
    cfg=load('host-seed');same(cfg['plan'],stamp(design()))
    logs,meta=acquire(cfg['seed'])
    h=write('host',logs)
    d=score(cfg['seed'],logs)
    save('host',dict(meta=meta,log=h,source=stamp(cfg),**d))
    for r in d['bytask']:print(r['task'],r['at3'],r['survivors'],r['chosen'],r['hits'],[x['wrong'] for x in r['scores'].values()])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:run()

