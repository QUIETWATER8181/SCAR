from common35 import *
import signed38,host36,subprocess
N=12
class Node(host36.Node):
    def __enter__(self):
        self.p=subprocess.Popen(['node','--disable-warning=ExperimentalWarning',str(ROOT/'real38.mjs')],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.meta=self.get(op='meta')
        return self
def plan():
    return dict(code=code('common35.py','signed38.py','frontier37.py','orientation38.py','real38.mjs'),
      premise='unateness supplied by host for the first five families. Last family deliberately violates it. Finite exhaustive labels used for evaluation only.',
      grouping='P37 audit matched assets plus 5x8 new fixtures, N=12, adaptive, random and capped. Cost per call.')
def prepare():
    seal('orientation-plan',plan())
    if (OUT/'orientation-seed.json').exists():return
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    tasks=load('proof-seed')['tasks'][-8:]
    for k in ('flip','pose','twins','priority','exact'):
        for i in range(8):
            active=rng.choices([0,1],k=N)
            groups=[rng.randrange(2 if k=='priority' else i%6+2) for _ in range(N)]
            groups[0]=0;groups[1]=1
            tasks.append(dict(kind=k,active=active,groups=groups,quota=1+i%5))
    seal('orientation-seed',dict(s=seed,tasks=tasks,plan=stamp(plan())))
def simulate(cfg,node=None,old=None):
    logs=[]
    for i,task in enumerate(cfg['tasks']):
        seen={}
        def buy(j):
            if j not in seen:seen[j]=node.ask(task,[unpack(j,N)])[0] if node else old[i]['gold'][j]
            return seen[j]
        live=signed38.run(N,buy,seed=SEED+i)
        gold=node.ask(task,[unpack(j,N) for j in range(1<<N)]) if node else old[i]['gold']
        assert all(gold[x]==b for x,b in seen.items())
        methods=dict(intervene=live,random=signed38.run(N,gold.__getitem__,'random',seed=SEED+i),
             capped=signed38.run(N,gold.__getitem__,cap=180,seed=SEED+i))
        logs.append(dict(id=i,gold=gold,results=methods))
        if node and i%8==7:print(i+1,flush=True)
    return logs
def score(cfg,logs):
    idx=defaultdict(Counter)
    base=read('proof',load('proof')['log'])[-8:]
    for j,(t,r) in enumerate(zip(cfg['tasks'],logs,strict=True)):
        y=r['gold']
        if j<8:assert y==base[j]['gold']
        try:signed38.evidence(N,dict(enumerate(y)));allowed=True
        except signed38.Contradiction:allowed=False
        assert allowed==(t['kind']!='exact')
        for a,z in r['results'].items():
            log=z['log'];paid=dict(log)
            assert all(y[k]==v for k,v in paid.items()) and len(paid)==len(log)
            if z['program']:
                same(signed38.proof(N,log),z['program'])
                ans=signed38.expand(z['program'])
            else:ans=[paid.get(k) for k in range(1<<N)]
            c=Counter(runs=1,calls=len(log),total=len(y),right=sum(b==x for b,x in zip(ans,y)),wait=ans.count(None),
                     wrong=sum(x!=None and x!=b for x,b in zip(ans,y)),detected=int(z['status']=='CONFLICT'),issued=int(z['status']=='TOTAL'))
            if allowed:assert c['wrong']==0 and (a=='capped' or c['issued'])
            for k in (t['kind'],'old' if j<8 else 'new' if allowed else 'negative'):idx[k,a].update(c)
    return {k:{m:idx[k,m] for m in ('intervene','random','capped')} for k in sorted(set(k for k,a in idx))}
def run():
    cfg=load('orientation-seed')
    same(cfg['plan'],stamp(plan()))
    with Node() as node:
        same(node.meta,load('host')['meta'])
        logs=simulate(cfg,node)
    s=score(cfg,logs)
    save('orientation',dict(source=stamp(cfg),log=write('orientation',logs),scores=s))
    for k in ('old','new','negative'):print(k,s[k])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:run()

