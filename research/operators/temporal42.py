"""The five deceptive clock-boundary cases lead to a new experiment:
learn operation identities per time slice, then infer a controller over identities."""
from common35 import *
import challenge35,refine35
from invention import compile_table,evaluate
def plan():
    return dict(code=code('temporal42.py','refine35.py','challenge35.py','invention.py','common35.py'),
        parent=stamp(load('challenge')),horizon=[16,21],test=[22,40],percase=120,scope='active operation depends on identified bit inputs, trigger action and its time, supplied cycle length at most four. Every complete truth table paid. No inference under unknown scope.',
        warning='adaptive follow-up to five mismatching programs. Generate independent clocks and late-switch negative controls. Compare frozen, extrapolated and scope-gated.',
        birth='derive first support and action without labels via intervention through 16, buy all patterns through 21. Reject missing evidence.')
def make():
    seal('temporal-plan',plan())
    if (OUT/'temporal-data.json').exists():return
    d=challenge35.dataset()['fresh']
    reports=load('challenge')['details']
    logs=read('challenge',load('challenge')['log'])
    old=[]
    for z,(tag,h,j,v) in zip(reports,logs,strict=True):
        if tag=='fresh' and z['learned'] and not z['exact']:
            r=d['cases'][j]['recipe']
            assert r['mode']=='spatial' and r['onset']==16
            old.append(dict(id=j,h=h,kind='prior',rule=r,initial=v['rule'],calls=v['calls']))
    assert len(old)==5
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    cases=[]
    for h in ('ink','ppt'):
        for k in range(24):
            kind='late' if k>=16 else 'periodic'
            n=rng.randrange(3,6)
            tabs=[]
            p=2 if kind=='late' else 1+k%4
            for _ in range(p):
                while True:
                    t=rng.choices((0,1),k=1<<n)
                    if t not in tabs and challenge35.ref.independent(t,n):break
                tabs.append(t)
            r=dict(onset=16,action=rng.randrange(3),conditions=[[a,rng.randrange(3)] for a in sorted(rng.sample(range(1,16),n))],
                   mode=kind,tables=tabs)
            cases.append(dict(id=len(cases),h=h,kind=kind,rule=r))
    seal('temporal-data',dict(seed=seed,cases=old+cases,plan=stamp(plan()),public=d['public']))
def oracle(h,w,r):
    if r['mode']=='spatial':return challenge35.oracle(h,w,r)
    memo=[]
    state=0
    for t,a in enumerate(w,1):
        prev=state
        state=(state&1,state^1,state|2)[a] if h=='ppt' else state^(4,1,2)[a]
        keep=prev!=state if h=='ppt' else a!=0
        if t>=16 and a==r['action']:
            k=int(t>=22) if r['mode']=='late' else (t-16)%len(r['tables'])
            pos=index([w[t-1-gap]==j for gap,j in r['conditions']])
            if r['tables'][k][pos]:keep=not keep
        if keep:memo.append(prev)
    return memo[-5:][::-1]
def infer_period(x,limit=4):
    return [p for p in range(1,limit+1) if all(x[i]==x[i%p] for i in range(p,len(x)))]
def certificate(length=6,maxp=4):
    # Double-check the finite implication for each possible pair of periods.
    for p,q in product(range(1,maxp+1),repeat=2):
        labels=list(range(p+q))
        for i in range(length):
            a,b=labels[i%p],labels[p+i%q]
            labels=[a if v==b else v for v in labels]
        if any(labels[i%p]!=labels[p+i%q] for i in range(math.lcm(p,q))):return False
    return True
def infer(public,query,initial,seed):
    model=initial['rel']
    if model['type']!='local' or initial['onset']!=16:return None
    rng=random.Random(seed)
    m=refine35.Experiment(public,query,SEED)
    m.action=initial['action']
    m.vars=dict(model['vars'])
    sequence=[]
    registry=[]
    sizes=[]
    try:
        for t in range(16,22):
            y=[]
            for j in range(1<<len(m.vars)):
                for _ in range(4):
                    v=m.point(j,t-1)
                    result=m.check(v,m.action)
                    if result!=None:break
                if result==None:raise refine35.Stop('hidden')
                y.append(result)
            if t==16 and y!=model['table']:raise refine35.Stop('changed')
            code=compile_table(y)
            if code not in registry:registry.append(code)
            sequence.append(registry.index(code))
            sizes.append(len(m.log))
        possible=infer_period(sequence)
        if not possible or not certificate():raise refine35.Stop('no period')
        return dict(log=list(m.log.items()),op=registry,modes=sequence,periods=possible,counts=sizes,valid=True)
    except refine35.Stop as e:
        return dict(log=list(m.log.items()),op=registry,modes=sequence,counts=sizes,valid=False,cause=str(e))
def replay(panel,w,initial,m):
    x=0;memo=[]
    for t,a in enumerate(w,1):
        keep=panel['normal'][x][a]
        if t>=16 and a==initial['action']:
            op=m['op'][m['modes'][(t-16)%m['periods'][0]]]
            v=[int(w[t-j-2]==z) for j,z in initial['rel']['vars']]
            if evaluate(op,v):keep=not keep
        if keep:memo.append(x)
        x=panel['graph'][x][a]
    return memo[-5:][::-1]
def runset(data):
    logs=[]
    for j,c in enumerate(data['cases']):
        h=c['h'];r=c['rule'];panel=data['public'][h]
        buy=lambda w:oracle(h,w,r)
        start=None
        if 'initial' in c:initial=c['initial']
        else:
            start=refine35.Experiment(panel,buy,SEED+j).run()
            initial=start['rule']
        proposal=infer(panel,buy,initial,SEED+j) if initial else None
        rng=random.Random(data['seed']+'held'+str(j))
        gold=[]
        for _ in range(120):
            w=rng.choices(range(3),k=rng.randint(22,40))
            gold.append([w,buy(w)])
        logs.append(dict(j=j,start=start,model=proposal,initial=initial,targets=gold))
    return logs
def score(data,logs):
    groups=defaultdict(Counter)
    for q,c in zip(logs,data['cases'],strict=True):
        h=c['h'];r=c['rule'];p=data['public'][h]
        m=q['model'];initial=q['initial']
        ok=m and m['valid']
        t=Counter(runs=1,calls=len(m['log']) if m else 0,built=bool(ok),oldWrong=0,oldWait=0,rawWrong=0,
                  rawWait=0,issued=0,wrong=0,wait=0,items=0)
        if m:
            for w,y in m['log']:assert list(y)==oracle(h,w,r)
            if ok:t['operators']+=len(m['op'])
        for w,y in q['targets']:
            assert y==oracle(h,w,r)
            t['items']+=1
            if not initial:t['oldWait']+=1
            elif refine35.replay(p,w,initial)!=y:t['oldWrong']+=1
            if not ok:t['rawWait']+=1
            else:
                v=replay(p,w,initial,m)
                t['rawWrong']+=v!=y
            # The experiment has a supplied guarantee only for the generated periodic family.
            if not ok or c['kind']!='periodic':t['wait']+=1
            else:
                t['issued']+=1
                t['wrong']+=v!=y
        groups[c['kind']].update(t)
    return dict(groups)
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:make()
    else:
        data=load('temporal-data');same(data['plan'],stamp(plan()))
        logs=runset(data)
        stats=score(data,logs)
        save('temporal',dict(source=stamp(data),log=write('temporal',logs),scores=stats))
        print(stats)

