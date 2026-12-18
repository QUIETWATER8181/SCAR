"""Independent finite checks, counterfactuals, and hostile or broken receipts."""
from common35 import *
from scar_ops import Replay,Review,Book,Scope,Receipt,Terms,Invalid,universe
from dataclasses import replace
import signed38,algebra39 as alg,temporal42,arity36,invention
def block_valid(y):
    # No use of the production representation or program enumerator.
    for A in combinations(range(6),3):
        if A[0]!=0:continue
        B=[i for i in range(6) if i not in A]
        a=[i for i in range(64) if not any(i>>j&1 for j in B)]
        b=[i for i in range(64) if not any(i>>j&1 for j in A)]
        if len({tuple(y[u+v] for u in a) for v in b})<=2 and len({tuple(y[u+v] for v in b) for u in a})<=2:return True
    return False
def algebra():
    rng=random.Random(SEED+505)
    u=universe()
    n=0
    # Test all 64 columns simultaneously for random programs by direct reconstruction.
    columns=[b.to_bytes(alg.COUNT//8,'little') for b in u.patterns]
    for i in rng.sample(range(alg.COUNT),4096):
        y=u.truth_at(i)
        assert y==[(col[i//8]>>(i%8))&1 for col in columns]
        assert block_valid(y)
        n+=64
    # Independent characterization by row and column rank, including negated and constant functions.
    for i in range(180):
        y=u.truth_at(rng.randrange(alg.COUNT))
        if i%3==0:y[rng.randrange(64)]^=1
        if i%3==1:y=rng.choices([0,1],k=64)
        s=u.all
        for x,v in enumerate(y):s=u.refine(s,x,v)
        assert bool(s)==block_valid(y)
        if s:assert u.common(s)==y
    for t in range(256):
        v=unpack(t,8)
        prog=invention.compile_table(v)
        assert all(invention.evaluate(prog,unpack(i,3))==x for i,x in enumerate(v))
        for sym in alg.permutations_of(t):assert alg.canonical(sym)==alg.canonical(t)
    return dict(cells=n,tables=180,three=256)
def signed():
    # All partial observations, all total functions, n=1..3. If we publish a
    # conclusion every signed-monotone completion must agree. We may abstain.
    count=0;inferred=0
    for n in (1,2,3):
        size=1<<n
        allf=[]
        for y in product((0,1),repeat=size):
            ok=any(all(y[a]<=y[b] for a in range(size) for b in range(size) if not ((b^p)&~(a^p))) for p in range(size))
            if ok:allf.append(y)
        for vals in product((None,0,1),repeat=size):
            known=[(j,a) for j,a in enumerate(vals) if a!=None]
            matches=[y for y in allf if all(y[j]==a for j,a in known)]
            count+=1
            try:r=signed38.expand(signed38.proof(n,known))
            except signed38.Contradiction:
                assert not matches
                continue
            if matches:
                for i,v in enumerate(r):
                    if v!=None:
                        assert all(y[i]==v for y in matches)
                        inferred+=int(vals[i]==None)
    return dict(partial=count,inferred=inferred)
def adversary():
    rows=read('accept',load('accept')['log'])
    u=universe()
    results=[]
    for r in rows:
        trace=r['trials']['hint']['log']
        hidden=[i for i in range(64) if i not in dict(trace)]
        y=r['truth']
        assert u.validate(trace,y)
        changes=[]
        for i in hidden:
            z=y[:];z[i]^=1
            assert not block_valid(z)
            assert all(z[a]==v for a,v in trace)
            changes.append(i)
        # Correctly unlicensed contexts: ask the host for the full, changed decision table.
        z=y[:];z[hidden[0]]^=1
        pin=Scope('negative',r['j']+1,'change','new scope',6)
        card=Review(Replay(pin,z),pin,Terms(64,True)).decide()
        assert card['spent']==64 and [v for i,v,m in card['answers']]==z and all(m=='MEASURED' for i,v,m in card['answers'])
        results.append(dict(id=r['j'],unseen=len(hidden),mutations=len(changes),fullCalls=card['spent']))
    return results
def guard():
    pin=Scope('test',1,'scratch','classifier',6,'two-triples')
    v=load('evolution-data')['episodes'][0]['rounds'][0]['values']
    def session(terms=Terms(64,True),book=None):return Review(Replay(pin,v),pin,terms,book)
    checks=[]
    def ok(k,x):
        assert x,k
        checks.append(k)
    def reject(fn):
        try:fn()
        except (Invalid,ValueError):return True
        return False
    a=session();card=a.decide()
    ok('broad proof',card['status']=='PROVED' and [x for i,x,b in card['answers']]==v)
    ok('one call',reject(lambda:a.decide()))
    ok('no write',not card['allowWrite'])
    ok('direct default',session(Terms(64)).decide()['spent']==64)
    ok('cheap',session(Terms(64,True,1,200)).decide()['status']=='DIRECT')
    ok('small',session().decide((1,2,3))['spent']==3)
    ok('negative',reject(lambda:session(Terms(-1))))
    ok('non-finite',reject(lambda:session(Terms(64,True,float('nan')))))
    ok('bool budget',reject(lambda:session(Terms(True))))
    ok('duplicate target',reject(lambda:session().decide((0,0))))
    ok('invalid idx',reject(lambda:session().decide((True,))))
    ok('zero',all(b=='DEFER' for i,x,b in session(Terms(0,True)).decide()['answers']))
    short=session(Terms(1,True,mandatory=(1,2))).decide()
    ok('hard first',short['answers'][1][-1]=='MEASURED' and short['answers'][2][-1]=='DEFER')
    for attr,w in [('version',2),('branch','other'),('task','new'),('source','different'),('contract','direct')]:
        a=session(Terms(64));a.decide()
        a.host.scope=replace(pin,**{attr:w})
        ok(attr,a.card()['status']=='RECHECK' and not a.card()['answers'])
        a.host.scope=pin
        ok('no revival '+attr,a.card()['status']=='RECHECK')
    for attr,w in [('seq',2),('seq',True),('fee',False),('id',True),('id',3),('bit',True),('bit',-1),('scope',None)]:
        a=session(Terms(64))
        old=a.host.get
        a.host.get=lambda x,j:replace(old(x,j),**{attr:w})
        z=a.decide()
        ok('bad '+attr+str(w),z['status']=='RECHECK' and z['spent']==1 and not z['answers'])
    a=session(Terms(64))
    def fail(*args):raise TimeoutError
    a.host.get=fail
    ok('interrupted',a.decide()['status']=='RECHECK')
    a=session(Terms(64))
    old=a.host.get
    def change(i,j):
        x=old(i,j);a.host.scope=replace(pin,version=2);return x
    a.host.get=change
    ok('inflight',a.decide()['status']=='RECHECK')
    q=Book()
    a=session(book=q);a.decide()
    ok('book stores',len(q.records)==1)
    a.revoke()
    ok('book revoke',not q.records and a.card()['status']=='RECHECK')
    q=Book();a=session(book=q);a.decide();b=session(book=q);b.decide()
    ok('duplicate evidence',len(q.records)==1 and not q.active)
    ok('period bound',temporal42.certificate(6,4) and not temporal42.certificate(5,4))
    # Any algorithm constrained to a wrong condition can certify an erroneous claim.
    changed=v[:]
    i=next(i for i,x,b in card['answers'] if b=='CONDITIONAL')
    changed[i]^=1
    x=Review(Replay(pin,changed),pin,Terms(64,True)).decide()
    ok('false structural premise',x['status']=='PROVED' and x['answers'][i][1]!=changed[i])
    return checks
def run():
    cases=adversary()
    return dict(checks=guard(),algebra=algebra(),signed=signed(),mutations=sum(x['mutations'] for x in cases),negative=cases)
if __name__=='__main__':
    assert __debug__
    x=run();save('checks',x)
    print(x['algebra'],x['signed'],x['mutations'],len(x['checks']))

