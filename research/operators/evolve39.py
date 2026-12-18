"""Longitudinal operator invention. The actor only sees source-independent numbered
6-bit membership receipts; templates, generator changes and target labels stay on the referee side."""
from common35 import *
from algebra39 import Universe,canonical,support,SPLITS,harvest,representative,mine,run,project
from invention import evaluate
import itertools
POLICIES=('cold','shuffle','hint','trust','fixed','scoped')
def design():
    return dict(code=code('evolve39.py','algebra39.py','invention.py','common35.py'),episodes=3,phase=16,
       task='unknown split of six anonymous bits into two triples, each mapped by arbitrary truth tables, then a two-input output; no identities. Training and target operators chosen after freeze.',
       waves='A-B-A, 3 source programs per alphabet, one retained across switch. One unrelated arrival every 7th task. 3 independent seeds.',
       admission='2 different prior tasks with exact structural proofs, last 9 tasks only. Capacity 3, expire and permit return. Full verification recomputed for any proposal.',
       baselines='cold, shuffle, hint vs denying unlisted models (trust), frozen first-phase library, and extra host promise (scoped). Count purchases, answered and erroneous held inputs at 12,16 or final. Scope and prices separate.',
       misuse='One-cell mutations and full-table comparisons as separate controls. Untrusted contexts do not inherit certification.')
def random_full(rng):
    while True:
        t=rng.randrange(256)
        if len(support(t))==3:return t
def task(rng,alphabet):
    refs=rng.choices(alphabet,k=2)
    def orient(t):
        p=rng.sample(range(3),3);b=rng.randrange(2)
        return [((t>>project(j,p))&1)^b for j in range(8)]
    left,right=map(orient,refs)
    perm=rng.sample(range(6),6)
    # Every input essential in both blocks. Arbitrary outer function with both inputs essential.
    mix=rng.choice([1,2,4,6,7,8,9,11,13,14])
    outputs=[]
    for x in range(64):
        u,v=left[project(x,perm[:3])],right[project(x,perm[3:])]
        outputs.append((mix>>(2*u+v))&1)
    return dict(ops=refs,values=outputs)
def prepare():
    seal('evolution-plan',design())
    if (OUT/'evolution-data.json').exists():return
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    episodes=[]
    for j in range(3):
        universe=sorted({canonical(t) for t in range(256) if len(support(t))==3})
        keys=rng.sample(universe,5)
        groups=[keys[:3],keys[2:],keys[:3]]
        rounds=[]
        for k in range(48):
            phase=k//16
            alphabet=groups[phase]
            if k%7==6:alphabet=rng.sample([x for x in universe if x not in keys],3)
            item=task(rng,alphabet)
            while any(item['values']==t['values'] for t in rounds):item=task(rng,alphabet)
            rounds.append(dict(**item,phase=phase,id=k,surprise=k%7==6,seed=rng.getrandbits(48)))
        episodes.append(dict(rounds=rounds,keys=keys))
    seal('evolution-data',dict(seed=seed,episodes=episodes,plan=stamp(design())))
class Pool:
    """Only repeated suboperators with independent behavior digests can become a hint."""
    def __init__(self):
        self.collection=[]
        self.events=[]
        self.active=[]
        self.seen=set()
    def cache(self):return tuple(self.active)
    def update(self,values):
        ident=stamp(values)
        if ident in self.seen:return
        self.seen.add(ident)
        ops=harvest(values)
        before=self.active[:]
        self.collection.append(ops)
        n=len(self.collection)
        hist=defaultdict(list)
        for i,items in enumerate(self.collection[-9:]):
            for item in items:hist[item].append(i)
        ranked=sorted([k for k,v in hist.items() if len(v)>=2],key=lambda k:(-len(hist[k]),-hist[k][-1],k))
        self.active=ranked[:3]
        for key in sorted(set(before)^set(self.active)):
            mode='retire' if key not in self.active else 'return' if any(x['op']==key for x in self.events) else 'admit'
            self.events.append(dict(at=n,op=key,state=mode,support=len(hist[key])))
def partial(u,log,keys,arm,cap):
    s=u.prior(tuple(sorted(keys))) if arm in ('trust','scoped') and keys else u.all
    for i,y in log[:cap]:s=u.refine(s,i,y)
    a=u.common(s)
    for i,b in log[:cap]:a[i]=b
    return a
def simulate(data):
    u=Universe()
    all_logs=[]
    for ep,seq in enumerate(data['episodes']):
        pool=Pool();fixed=()
        for i,q in enumerate(seq['rounds']):
            cache=pool.cache()
            if i==16:fixed=cache
            y=q['values']
            allowed=all(key in cache for key in q['ops'])
            computed={}
            def ask(arm,keys):
                key=arm,tuple(sorted(keys))
                if key not in computed:computed[key]=u.learn(y.__getitem__,keys,arm,seed=q['seed'])
                return computed[key]
            trials={}
            for a in POLICIES:
                keys=fixed if a=='fixed' and i>=16 else cache
                if a=='cold':keys=()
                method='shuffle' if a=='shuffle' else 'trust' if a=='trust' or a=='scoped' and allowed else 'hint'
                if method=='shuffle':keys=()
                if not keys and method=='trust':method='hint'
                z=ask(method,keys)
                trials[a]=dict(keys=keys,policy=method,**z)
            r=trials['hint']
            assert r['closed'] and r['answers']==y and u.validate(r['log'],r['answers'])
            # No unobserved truth is supplied for updating the next-round library.
            pool.update(r['answers'])
            all_logs.append(dict(ep=ep,id=i,trials=trials,cache=cache,after=pool.cache(),approved=allowed))
            if i%16==15:print(ep,i+1,flush=True)
    return all_logs
def score(data,logs):
    u=Universe()
    stats=defaultdict(Counter)
    events=[]
    samples=[]
    iterator=iter(logs)
    for ep,seq in enumerate(data['episodes']):
        pool=Pool();fixed=()
        for i,q in enumerate(seq['rounds']):
            v=next(iterator)
            if i==16:fixed=pool.cache()
            assert v['ep']==ep and v['id']==i and v['approved']==all(x in pool.active for x in q['ops'])
            same(pool.active,v['cache'])
            y=q['values']
            for a,r in v['trials'].items():
                keys=fixed if a=='fixed' and i>=16 else pool.cache()
                same(r['keys'],[] if a in ('shuffle','cold') else keys)
                assert not r['allowWrite'] and len(dict(r['log']))==len(r['log'])
                assert all(y[x]==t for x,t in r['log'])
                if a!='trust':assert r['closed'] and r['answers']==y
                if r['policy']!='trust':assert u.validate(r['log'],r['answers'])
                t=Counter(n=1,paid=len(r['log']),tasks=64,correct=0,wrong=0,wait=0,success=r['answers']==y,
                          installed=bool(r['keys']),hostGrant=v['approved'],broadProof=u.validate(r['log'],r['answers']))
                for x,z in zip(r['answers'],y):t['wait' if x==None else 'correct' if x==z else 'wrong']+=1
                for budget in (12,16):
                    ans=partial(u,r['log'],r['keys'],a if r['policy']=='trust' else 'hint',budget)
                    t['ok'+str(budget)]=sum(x==z for x,z in zip(ans,y))
                    t['err'+str(budget)]=sum(x!=None and x!=z for x,z in zip(ans,y))
                for key in ['all','phase'+str(q['phase']),'covered' if v['approved'] else 'other','surprise' if q['surprise'] else 'normal']:
                    stats[key,a].update(t)
            learned=v['trials']['hint']['answers']
            for candidate in mine(learned):
                assert all(run(candidate,x)==y[x] for x in range(64))
            pool.update(learned);same(v['after'],pool.cache())
            for op in pool.active:assert index(evaluate(representative(op),unpack(j,3)) for j in range(8))==op
        events.append(pool.events)
    assert next(iterator,None)==None
    return dict(events=events,scores={k:{a:dict(stats[k,a]) for a in POLICIES} for k in sorted(set(k for k,a in stats))})
def main():
    data=load('evolution-data')
    same(data['plan'],stamp(design()))
    t=perf_counter()
    logs=simulate(data)
    h=write('evolution',logs)
    details=score(data,logs)
    save('evolution',dict(source=stamp(data),log=h,seconds=perf_counter()-t,**details))
    print(details['scores']['all'])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:main()

