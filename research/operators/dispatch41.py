"""Price-aware validation on additional local compound functions.
This is a policy sensitivity simulation over measured time, not a service invoice."""
from common35 import *
from scar_ops import Scope,Review,Terms,Book,Receipt
from accept40 import Node,Source
from statistics import mean,median
import algebra39 as alg
def plan():
    return dict(code=code('dispatch41.py','scar_ops.py','accept40.py','invention.py','algebra39.py','real40.mjs'),
        costs=stamp(load('accept')),scenarios=96,
        setup='eight blocks, rotated drift, paired synthetic combinations of local project outputs. Independent seeds, no training with the quoted validation config. Vary price, batching, and forced items.',
        accounting='estimated mean total = calibrated local ms + quoted marginal delay per Boolean reply. A batch-enabled host pays once. Test uses actual measured local costs and adds simulated delays only in scoring. No waiting or remote calls.',
        safety='no structural premise on negative controls. All manual obligations must be directly observed. No writes.')
def calibrate():
    base=load('accept')
    rate={}
    for key in ['cold','hint','direct','batch']:
        rate[key]=dict(cpu=base['totalMs'][key]/96,calls=base['groups']['all'][key]['calls']/96 if key!='batch' else 1.)
    return rate
def choose(cost,lag,batch,obligation=False,licensed=True,has_prior=True):
    choices=['direct']
    if batch:choices.append('batch')
    if not obligation and licensed:
        choices+=['cold']
        if has_prior:choices+=['hint']
    return min(choices,key=lambda k:cost[k]['cpu']+lag*cost[k]['calls'])
def prepare():
    seal('dispatch-plan',plan())
    if (OUT/'dispatch-seed.json').exists():return
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    tasks=[]
    groups=[['advance','pending','team'],['visible','review','one'],['enemy','same','first']]
    for i in range(96):
        g=(i//16)%3
        keys=groups[g] if i%5 else sum(groups,[])
        a,b=rng.choices(keys,k=2)
        order=rng.sample(range(6),6)
        neg=[0]*6 if g!=1 else rng.choices((0,1),k=6)
        mix=rng.choice([[0,1,1,0],[0,0,0,1],[0,1,1,1],[1,0,0,1],[0,0,1,0]])
        tasks.append(dict(spec=dict(a=a,b=b,order=order,neg=neg,join=mix),
            lag=rng.choice([0,0,4,16,32,80,150,300]),batch=rng.random()<.25,
            must=rng.random()<.10,licensed=rng.random()>.12))
    seal('dispatch-seed',dict(tasks=tasks,seed=seed,plan=stamp(plan())))
def exercise(node,d):
    rates=calibrate()
    store=Book()
    logs=[]
    for j,job in enumerate(d['tasks']):
        spec=job['spec']
        def get(i):return node.ask(spec,[unpack(i,6)])[0]
        pin=Scope('trial',j+1,'audit','paired',6,'two-triples' if job['licensed'] else 'direct')
        route=choose(rates,job['lag'],job['batch'],job['must'],job['licensed'],bool(store.active))
        # Compute chosen route before observing any truth from this task.
        times={};traces={}
        for a in ['cold','hint','direct','batch']:
            if a=='batch':
                if not job['batch']:continue
                t=perf_counter()
                truth=node.ask(spec,[unpack(i,6) for i in range(64)])
                times[a]=1000*(perf_counter()-t)
                traces[a]=dict(paid=1,answers=truth)
                continue
            if a!='direct' and (job['must'] or not job['licensed']):continue
            host=Source(pin,get)
            t=perf_counter()
            session=Review(host,pin,Terms(64,a!='direct',1,0))
            if a=='hint':
                local=Book()
                local.active=tuple(store.active)
                session.book=local
            card=session.decide()
            times[a]=1000*(perf_counter()-t)
            assert not card['allowWrite']
            traces[a]=dict(paid=card['spent'],log=host.log,answers=[v for _,v,_ in card['answers']])
        values=traces[route]['answers']
        before=store.active
        store._advance()
        if route in ('cold','hint'):
            assert __import__('scar_ops').universe().validate(traces[route]['log'],values)
            store._accept(pin,values)
        assert all(x['answers']==values for x in traces.values())
        logs.append(dict(id=j,route=route,times=times,paths=traces,prior=before,after=store.active))
        if j%16==15:print('policy',j+1,flush=True)
    return logs
def score(d,logs,redo=False):
    rates=calibrate()
    store=Book()
    c=Counter()
    tally=defaultdict(Counter)
    for j,(job,r) in enumerate(zip(d['tasks'],logs,strict=True)):
        pin=Scope('trial',j+1,'audit','paired',6,'two-triples' if job['licensed'] else 'direct')
        same(store.active,r['prior'])
        route=choose(rates,job['lag'],job['batch'],job['must'],job['licensed'],bool(store.active))
        assert route==r['route']
        v=r['paths']['direct']['answers']
        for a,t in r['paths'].items():
            assert v==t['answers']
            if a not in ('direct','batch'):
                assert not job['must'] and job['licensed']
                assert __import__('scar_ops').universe().validate(t['log'],v)
            if a!='batch':
                assert len(t['log'])==len(dict(t['log']))==t['paid'] and all(v[i]==x for i,x in t['log'])
                if redo:
                    h=Source(pin,v.__getitem__)
                    bk=None
                    if a=='hint':
                        bk=Book();bk.active=store.active
                    card=Review(h,pin,Terms(64,a!='direct'),bk).decide()
                    same(h.log,t['log']);assert [x for i,x,k in card['answers']]==v
        c[route]+=1
        store._advance()
        if route in ('cold','hint'):store._accept(pin,v)
        same(store.active,r['after'])
        ms={a:r['times'][a]+job['lag']*t['paid'] for a,t in r['paths'].items()}
        direct='batch' if job['batch'] else 'direct'
        for group in ('all','batch' if job['batch'] else 'local' if job['lag']==0 else 'unbatched-delay'):
            tally[group].update(dict(tasks=1,results=len(v),measured=r['paths'][route]['paid'] if route!='batch' else 64,
               selectedMs=ms[route],directMs=ms[direct],lowerMs=min(ms.values()),losses=ms[route]>ms[direct],
               coldMs=ms.get('cold',ms[direct]),selectedCPU=r['times'][route],directCPU=r['times'][direct]))
    return dict(calibration=rates,counts=c,scores=dict(tally),events=store.events)
def run():
    d=load('dispatch-seed')
    same(d['plan'],stamp(plan()))
    with Node() as host:
        same(load('accept')['meta'],host.meta)
        logs=exercise(host,d)
    h=write('dispatch',logs)
    r=score(d,logs)
    save('dispatch',dict(source=stamp(d),log=h,**r))
    print(r['counts'],r['scores']['all'])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:run()

