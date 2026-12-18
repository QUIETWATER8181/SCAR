"""Closing holdout: compare retention schedules on previously unseen life cycles.
Counterfactuals are computed only AFTER a complete broad proof and never call
the hidden service. Count shadow planning separately from service purchases."""
from common35 import *
import algebra39 as alg,evolve39 as lesson
from statistics import mean
ARMS=('none','locked','recent','frequent','renew','adaptive')
STAGES=('stable','change','diffuse','return')
N=48
def plan():
    return dict(code=code('value43.py','common35.py','algebra39.py','evolve39.py','invention.py'),
          arms=ARMS,episodes=4,length=N,phases=STAGES,capacity=3,
          active='Earlier TTL schedule compared with fixed, least-recently-used, lifetime counts and adaptive. At least two independent earlier signatures before inclusion.',
          adaptive='Choose minimum exponentially weighted shadow losses over past tasks only. Decay 0.75, charge one artificial query unit per installation and 0.10 per active op per round. Re-evaluate acquisition only from completed broad proofs. No future observations.',
          primary='report service queries separately, prices, conditional validity, wall time, and costs of replaying shadows. No guarantee that a learned schedule wins.',
          holdout='fresh seeds. Each of four episodes uses a new collection of random functions; four equally long phases. No payload overlap with previous tables.')
def prepare():
    seal('value-plan',plan())
    if (OUT/'value-data.json').exists():return
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    prev={stamp(q['values']) for ep in load('evolution-data')['episodes'] for q in ep['rounds']}
    prev.update(stamp(q['truth']) for q in read('accept',load('accept')['log']))
    possible=sorted(set(alg.canonical(i) for i in range(256) if len(alg.support(i))==3))
    episodes=[]
    for e in range(4):
        a,b,c,d,f,g=rng.sample(possible,6)
        records=[]
        for i in range(N):
            family=i//12
            pool=([a,b,c],[d,f,g],possible,[a,b,c])[family]
            for _ in range(500):
                q=lesson.task(rng,pool)
                h=stamp(q['values'])
                if h not in prev:break
            assert h not in prev
            prev.add(h)
            records.append(q)
        episodes.append(records)
    seal('value-data',dict(seed=seed,plan=stamp(plan()),episodes=episodes))
def candidates(history):
    def select(seq,mode):
        by=defaultdict(list)
        for n,x in enumerate(seq):
            for j in x:by[j].append(n)
        def key(x):return (-by[x][-1],-len(by[x]),x) if mode=='recent' else (-len(by[x]),-by[x][-1],x)
        return tuple(sorted(sorted([k for k,v in by.items() if len(v)>=2],key=key)[:3]))
    return dict(none=(),locked=select(history[:12],'count'),recent=select(history,'recent'),
                frequent=select(history,'count'),renew=select(history[-9:],'count'))
def choose(loss,options,old):
    # Look only at earlier shadow losses and the actual fee of switching now.
    # Deterministic tie resolution; no hidden phase indicator.
    return min(loss,key=lambda arm:(loss[arm]+len(set(options[arm])-set(old)),-int(arm=='none'),arm))
def simulate(data):
    u=alg.Universe()
    records=[]
    for e,episode in enumerate(data['episodes']):
        hist=[]
        previous={a:() for a in ARMS}
        prices={a:0 for a in ARMS[:-1]}
        for i,q in enumerate(episode):
            choices=candidates(hist)
            selection=choose(prices,choices,previous['adaptive'])
            choices['adaptive']=choices[selection]
            # Pay for the actual path, before any shadow trial can see a label.
            main=choices['adaptive']
            t=perf_counter()
            chosen=u.learn(q['values'].__getitem__,main)
            assert chosen['closed'] and u.validate(chosen['log'],chosen['answers'])
            paid_ms=1000*(perf_counter()-t)
            proof=chosen['answers']
            t=perf_counter()
            memo={main:chosen['log']}
            for keys in choices.values():
                if keys in memo:continue
                replay=u.learn(proof.__getitem__,keys)
                assert replay['answers']==proof
                memo[keys]=replay['log']
            row={a:[list(keys),memo[keys]] for a,keys in choices.items()}
            records.append(dict(e=e,i=i,picked=selection,experts=row,learnMs=paid_ms,shadowMs=1000*(perf_counter()-t)))
            hist.append(alg.harvest(proof))
            for a,k in choices.items():
                installs=len(set(k)-set(previous[a]))
                if a!='adaptive':prices[a]=.75*prices[a]+len(memo[k])+installs+.1*len(k)
                previous[a]=k
            if i%12==11:print(e,i+1,flush=True)
    return records
def score(data,records):
    u=alg.Universe()
    it=iter(records);tot=defaultdict(Counter)
    counts=Counter()
    phase=defaultdict(Counter)
    for e,ep in enumerate(data['episodes']):
        hist=[];previous=dict.fromkeys(ARMS,())
        prices={a:0 for a in ARMS[:-1]}
        for i,q in enumerate(ep):
            r=next(it)
            assert (e,i)==(r['e'],r['i'])
            c=candidates(hist)
            winner=choose(prices,c,previous['adaptive'])
            assert winner==r['picked']
            counts[winner]+=1
            c['adaptive']=c[winner]
            checked=set()
            for a,k in c.items():
                held,trial=r['experts'][a]
                assert tuple(held)==k and len(k)<=3
                if k not in checked:
                    assert u.validate(trial,q['values'])
                    checked.add(k)
                new=len(set(k)-set(previous[a]))
                lost=len(set(previous[a])-set(k))
                cost=len(trial)+new+.1*len(k)
                if a!='adaptive':prices[a]=.75*prices[a]+cost
                previous[a]=k
                v=Counter(calls=len(trial),add=new,drop=lost,size=len(k),cost=cost,rounds=1)
                for key in ['all',STAGES[i//12],'episode'+str(e)]:tot[key,a].update(v)
            hist.append(alg.harvest(q['values']))
    assert next(it,None)==None
    return dict(scores={k:{a:dict(tot[k,a]) for a in ARMS} for k in sorted(set(g for g,a in tot))},
          chosen=counts,learn=sum(x['learnMs'] for x in records),shadow=sum(x['shadowMs'] for x in records))
def main():
    d=load('value-data')
    same(d['plan'],stamp(plan()))
    rows=simulate(d)
    h=write('value',rows)
    r=score(d,rows)
    save('value',dict(source=stamp(d),log=h,**r))
    print(r['scores']['all'],r['chosen'])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:main()

