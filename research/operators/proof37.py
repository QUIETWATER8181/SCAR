"""Prospective finite-grid experiment with both declared and violated assumptions."""
from common35 import *
import host36,frontier37 as engine,arity36
import subprocess
class Node(host36.Node):
    def __enter__(self):
        self.p=subprocess.Popen(['node','--disable-warning=ExperimentalWarning',str(ROOT/'real37.mjs')],cwd=ROOT,
                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.meta=self.get(op='meta')
        return self
ARMS=('direct','random','guided','transfer')
N=12
def design():
    return dict(code=code('frontier37.py','proof37.py','real37.mjs','common35.py'),
        parents=stamp(load('host')),n=N,arms=ARMS,sources='16 earlier handles, 8 each of 5 new variants. 4096 cells per handle.',
        gate='Declared nondecreasing property required independently. Priority violations are controls only. Direct verification fallback. One query = one reset Boolean outcome.',
        optional='Replay previous count-plane on entire 12-dimensional grid as negative control. Relearn if not transferable. First 16 used to design tests, no training/test independence claim.')
def prepare():
    seal('proof-plan',design())
    if (OUT/'proof-seed.json').exists():return
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    tasks=[dict(kind='original',task=list(x)) for x in host36.TASKS]
    for k in ('aliases','quota','obstacle','review','priority'):
        for j in range(8):
            groups=[rng.randrange(2 if k=='priority' else 2+j%6) for _ in range(N)]
            active=[int(rng.random()<.8) for _ in range(N)]
            if k=='priority':
                groups[0]=0;groups[1]=1
            tasks.append(dict(kind=k,groups=groups,active=active,quota=1+j%4))
    seal('proof-seed',dict(seed=seed,tasks=tasks,plan=stamp(design())))
def decide(j,arm,buy):
    # A pre-existing learned concept only gives a probe ordering. Not one answer is purchased for free.
    prior=load('host')['bytask'][j]['chosen'] if j<16 else None
    hint=None
    if arm=='transfer':
        if prior:hint=lambda t:arity36.predict(prior,(t,N-t))
        else:hint=lambda t:t>=2
    return engine.run(N,buy,arm,SEED+j,prior=hint)
def simulate(cfg,node=None,original=None):
    logs=[]
    for j,task in enumerate(cfg['tasks']):
        cache={}
        def get(i):
            if i not in cache:
                cache[i]=(node.ask(task,[unpack(i,N)])[0] if node else original[j]['gold'][i])
            return cache[i]
        z=decide(j,'guided',get)
        full=(node.ask(task,[unpack(i,N) for i in range(1<<N)]) if node else original[j]['gold'])
        assert all(full[x]==b for x,b in cache.items())
        trials={a:(z if a=='guided' else decide(j,a,full.__getitem__)) for a in ARMS}
        logs.append(dict(j=j,gold=full,trials=trials))
        if node and j%8==7:print(j+1,flush=True)
    return logs
def score(cfg,logs):
    table=defaultdict(Counter)
    details=[]
    for j,(task,d) in enumerate(zip(cfg['tasks'],logs,strict=True)):
        assert d['j']==j
        gold=d['gold']
        contract=engine.valid(N,gold)
        assert contract==(task['kind']!='priority')
        old=load('host')['bytask'][j]['chosen'] if j<16 else None
        wrong=sum(arity36.predict(old,(i.bit_count(),N-i.bit_count()))!=v for i,v in enumerate(gold)) if old else None
        classes=engine.learned_symmetries(N,gold)
        result=dict(id=j,oldErrors=wrong,classes=classes)
        for a,r in d['trials'].items():
            seen=dict(r['log'])
            assert len(seen)==len(r['log']) and all(gold[x]==y for x,y in seen.items())
            c=Counter(runs=1,asked=len(seen),decisions=len(gold),verified=len(seen),wrong=0,conditionallyInferred=0,
                      falseCertificate=0,measuredOnly=int(a=='direct'),conflict=r['status']=='CONFLICT')
            if r['op']:
                assert engine.check(r['op'],r['log']) and r['status']=='CERTIFIED'
                c['min']=len(r['op']['min']);c['max']=len(r['op']['max'])
                c['lower']=c['min']+c['max']
                c['wrong']=sum(engine.apply(r['op'],i)!=v for i,v in enumerate(gold))
                c['falseCertificate']=int(bool(c['wrong']))
                c['conditionallyInferred']=len(gold)-len(seen)
                if contract:
                    assert c['wrong']==0 and c['lower']<=len(seen)
                    same(engine.compile_map(N,gold),r['op'])
            elif contract:assert len(seen)==len(gold)
            result[a]=dict(c)
            for label in ('valid' if contract else 'outside',task['kind']):table[label,a].update(c)
        details.append(result)
    return dict(details=details,scores={k:{a:dict(table[k,a]) for a in ARMS} for k in sorted({k for k,a in table})})
def run():
    cfg=load('proof-seed')
    same(cfg['plan'],stamp(design()))
    t=perf_counter()
    with Node() as node:
        same(node.meta,load('host')['meta'])
        logs=simulate(cfg,node)
    h=write('proof',logs)
    results=score(cfg,logs)
    save('proof',dict(seed=stamp(cfg),log=h,elapsed=perf_counter()-t,**results))
    for k in ('valid','original','outside'):
        print(k,[(a,x['asked'],x['wrong'],x.get('lower'),x['decisions']) for a,x in results['scores'][k].items()])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:run()

