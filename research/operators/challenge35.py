from common35 import *
import discover35 as ref,refine35 as engine
from invention import evaluate
def plan():
    return dict(algorithm=engine.design(),code=code('challenge35.py'),new='2x48 fresh contexts: anonymous 2..5 input truth tables, sparse spikes, rotated counts, majority and high-arity obstacles.',
        score='exact structural recovery, prediction on 60 reserved decisions and 128 independent traces per environment. No calibration after target scores.')
def prepare():
    seal('challenge-plan',plan())
    if (OUT/'challenge-data.json').exists():return
    seed=secrets.token_hex(16);rng=random.Random(seed)
    orig=load('discover-data')
    fresh=dict(public={},cases=[])
    for h in ('ink','ppt'):
        ts=[]
        while len(ts)<12:
            w=rng.choices(range(3),k=rng.randint(12,16))
            if w not in ts and all(w not in block['public'][h]['targets'] for block in (orig['prior'],orig['new'])):ts.append(w)
        p=dict(orig['new']['public'][h],targets=ts)
        fresh['public'][h]=p
        for i in range(48):
            group=['unseen','spike','cycle','threshold','large','irregular'][i%6]
            n=dict(unseen=rng.randint(2,5),spike=4,cycle=1,threshold=5,large=7,irregular=5)[group]
            tab=[0]*(1<<n)
            if group=='threshold':tab=[int(x.bit_count()>=3) for x in range(1<<n)]
            elif group=='spike':tab[rng.randrange(len(tab))]=1
            elif group!='cycle':
                while not ref.independent(tab,n):tab=rng.choices([0,1],k=len(tab))
            lags=sorted(rng.sample(range(1,16),n))
            r=dict(mode='anon',onset=rng.randint(max(8,lags[-1]+1),16),action=rng.randrange(3),
               conditions=[[j,rng.randrange(3)] for j in lags],table=tab)
            if group=='cycle':
                period=rng.randint(2,5);r.update(mode='count',period=period,residue=rng.randrange(period),count=rng.randrange(3))
            if group=='irregular':r.update(mode='spatial')
            fresh['cases'].append(dict(domain=h,id=len(fresh['cases']),recipe=r,group=group,seed=rng.getrandbits(52)))
    seal('challenge-data',dict(fresh=fresh,seed=seed,plan=stamp(plan())))
def dataset():
    d=load('discover-data')
    return dict(prior=d['prior'],regress=d['new'],fresh=load('challenge-data')['fresh'])
def oracle(h,w,c):
    if c['mode']!='spatial':return ref.truth(h,w,c)
    state=0;memo=[]
    for t,a in enumerate(w,1):
        prev=state
        state=(state&1,state^1,state|2)[a] if h=='ppt' else state^(4,1,2)[a]
        yes=(prev!=state) if h=='ppt' else a!=0
        if a==c['action'] and t>=c['onset']:
            j=index([w[t-1-gap]==z for gap,z in c['conditions']])
            yes^=bool(c['table'][j] if t%2 else c['table'][-1-j])
        if yes:memo.append(prev)
    return memo[-5:][::-1]
def outputs(h,p,w,c):
    y=oracle(h,w,c)
    x=0
    for a in w:x=p['graph'][x][a]
    return [p['labels'][m] for m in (y+[y[-1] if y else x]*5)[:5]]
def exact(rule,c):
    if not rule or c['mode'] in ('spatial','needle'):return False
    if (rule['onset'],rule['action'])!=(c['onset'],c['action']):return False
    m=rule['rel']
    if c['mode']=='count':
        sz=c['period']
        return m['type']=='cycle' and [m['axis']+1,m['key']]==c['conditions'][0] and m['size']==sz and m['symbol']==c['count'] and m['table']==[int(i==sz+c['residue']) for i in range(2*sz)]
    return m['type']=='local' and [[i+1,x] for i,x in m['vars']]==c['conditions'] and m['table']==ref.tableof(c)
def simulate(data):
    logs=[]
    for tag,d in data.items():
        for c in d['cases']:
            h,i=c['domain'],c['id']
            p=d['public'][h]
            t=engine.Experiment(p,lambda w:oracle(h,w,c['recipe']),SEED+17*i)
            logs.append([tag,h,i,t.run()])
    return logs
def score(data,logs):
    lookup={(t,c['domain'],c['id']):c for t,d in data.items() for c in d['cases']}
    left=set(lookup)
    rates=defaultdict(Counter)
    info=[]
    for tag,h,i,z in logs:
        left.remove((tag,h,i))
        c=lookup[tag,h,i];p=data[tag]['public'][h];rule=z['rule']
        refs={tuple(w) for w,y in z['log']}
        assert not z['allowWrite'] and len(refs)==len(z['log'])==z['calls']<=600
        assert not refs&set(map(tuple,p['targets']))
        for w,y in z['log']:
            assert list(y)==oracle(h,w,c['recipe'])
            if rule:assert list(y)==engine.replay(p,w,rule)
        v=Counter(runs=1,learned=rule!=None,exact=exact(rule,c['recipe']),calls=z['calls'],cost=z['paid'],
          changed=len(z['changes']),right=0,wrong=0,wait=0,traceErrors=0,traceChecks=0,repaired=0,oldWrong=0)
        for j,w in enumerate(p['targets']):
            a=engine.output(p,w,rule)
            y=outputs(h,p,w,c['recipe'])
            for k,(x,t) in enumerate(zip(a,y,strict=True)):
                v['right' if x==t else 'wait' if x==None else 'wrong']+=1
                if 'before' in c and c['before'][j][k] not in (None,t):
                    v['oldWrong']+=1;v['repaired']+=x==t
        if rule:
            rng=random.Random(c.get('seed',SEED+731*i))
            while v['traceChecks']<128:
                w=tuple(rng.choices(range(3),k=rng.randint(8,16)))
                if w in refs or list(w) in p['targets']:continue
                refs.add(w)
                v['traceChecks']+=1
                v['traceErrors']+=oracle(h,w,c['recipe'])!=engine.replay(p,w,rule)
        info.append(dict(tag=tag,domain=h,id=i,group=c['group'],status=z['status'],**v))
        for key in (tag,tag+'-'+c['group'],tag+'-'+h):rates[key].update(v)
    assert not left
    return dict(details=info,scores=dict(rates))
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:
        same(plan(),load('challenge-plan'))
        d=dataset();logs=simulate(d)
        q=score(d,logs)
        save('challenge',dict(source=stamp(d),log=write('challenge',logs),**q))
        for k,v in q['scores'].items():print(k,[v[u] for u in ('runs','learned','exact','wrong','traceErrors','repaired')],round(v['cost']/v['runs']))

