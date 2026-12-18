"""Final matched simulation on new compositions of actual local outputs.
The pairing and the top truth table are artificial. Both inputs of the top operator
come from real pure functions. No source identifiers cross into the learner."""
from common35 import *
from scar_ops import Review,Book,Replay,Scope,Terms,Receipt
import algebra39 as alg, host36,subprocess
from statistics import median,mean
def plan():
    return dict(code=code('accept40.py','scar_ops.py','algebra39.py','real40.mjs','signed38.py','frontier37.py','invention.py'),
       workloads='four 24-task phases, anonymous rebindings. Reuse vs cold vs fixed-payment direct. No control over host authorization. Price = 1 Boolean question. Synthetic combination, not a user workflow.',
       controls='every 5th case is run with predesignated mandatory inputs 0,63 for all strategies; outside-scope single-bit stress is not permitted to use the premise.',
       budget=64,metric='144 synthetic tables earlier. Here 96 new compiled functions; 6144 decisions. Check every outcome; compare equally weighted query counts, time, counterexamples, rollback and cost-aware route.')
def prepare():
    seal('accept-plan',plan())
    if (OUT/'accept-seed.json').exists():return
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    hosts=[]
    groups=[['pending','advanced','team'],['enemy','visible','first'],['review','one','same'],['pending','advanced','team']]
    for g,base in enumerate(groups):
        for j in range(24):
            a,b=rng.choices(base,k=2)
            if j%9==8:a=rng.choice(groups[(g+1)%3])
            hosts.append(dict(a=a.replace('advanced','advance'),b=b.replace('advanced','advance'),order=rng.sample(range(6),6),
             neg=[rng.randrange(2) for _ in range(6)] if g==2 else [0]*6,
             join=rng.choice([[0,1,1,0],[0,0,0,1],[0,1,1,1],[1,0,0,1]])))
    seal('accept-seed',dict(seed=seed,plan=stamp(plan()),hosts=hosts))
class Node(host36.Node):
    def __enter__(self):
        self.p=subprocess.Popen(['node','--disable-warning=ExperimentalWarning',str(ROOT/'real40.mjs')],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.meta=self.get(op='meta')
        return self
class Source:
    def __init__(self,scope,query):
        self.scope=scope;self.query=query;self.log=[]
    def pin(self):return self.scope
    def get(self,i,nonce):
        y=self.query(i)
        self.log.append([i,y])
        return Receipt(self.scope,i,nonce,y)
def request(pin,get,j,book,arm):
    hard=(0,63) if j%5==0 else ()
    terms=Terms(64,arm!='direct',.001 if arm=='price' else 1,1 if arm=='price' else 0,hard)
    host=Source(pin,get)
    app=Review(host,pin,terms,book if arm=='hint' else None)
    start=perf_counter()
    card=app.decide()
    ms=1000*(perf_counter()-start)
    assert not card['allowWrite']
    return dict(card=card,log=host.log),ms
def gather(cfg):
    rows=[]
    store=Book()
    with Node() as node:
        for j,task in enumerate(cfg['hosts']):
            pin=Scope('lab',j+1,'comparison','combined',6,'two-triples')
            def get(i):return node.ask(task,[unpack(i,6)])[0]
            trials={}
            timing={}
            order=['hint','cold','direct']
            for a in order[j%3:]+order[:j%3]:
                trials[a],timing[a]=request(pin,get,j,store,a)
            # Host recomputes every answer in one independent call for grading.
            start=perf_counter()
            y=node.ask(task,list(map(lambda i:unpack(i,6),range(64))))
            timing['batch']=1000*(perf_counter()-start)
            trials['price'],timing['price']=request(pin,y.__getitem__,j,None,'price')
            rows.append(dict(j=j,truth=y,trials=trials,milliseconds=timing,cache=store.active))
            if j%16==15:print(j+1,flush=True)
        return rows,node.meta,store.events
def score(cfg,rows,redo=False):
    stats=defaultdict(Counter)
    b=Book()
    diffs=[]
    for j,(spec,item) in enumerate(zip(cfg['hosts'],rows,strict=True)):
        assert item['j']==j
        y=item['truth']
        pin=Scope('lab',j+1,'comparison','combined',6,'two-triples')
        for arm,t in item['trials'].items():
            if redo:same(request(pin,y.__getitem__,j,b,arm)[0],t)
            card=t['card']
            assert card['spent']==len(t['log'])==len(dict(t['log']))<=64 and not card['allowWrite']
            assert all(y[i]==v for i,v in t['log'])
            assert [r for i,r,m in card['answers']]==y
            if j%5==0:assert all(card['answers'][x][2]=='MEASURED' for x in (0,63))
            if arm in ('direct','price'):assert len(t['log'])==64
            else:
                assert card['status']=='PROVED' and alg.Universe.validate(__import__('scar_ops').universe(),t['log'],y)
                m=card['program']
                if 'outer' in m:assert all(alg.run(m,x)==v for x,v in enumerate(y))
            c=Counter(calls=len(t['log']),tasks=64,templates=int(card['status']=='PROVED'),rows=1,inferred=sum(m=='CONDITIONAL' for i,x,m in card['answers']))
            for label in ('all','phase'+str(j//24)):stats[label,arm].update(c)
        if redo:same(item['cache'],b.active)
        diffs.append(len(item['trials']['hint']['log'])-len(item['trials']['cold']['log']))
    return dict(groups={k:{a:dict(stats[k,a]) for a in ('hint','cold','price','direct')} for k in ['all','phase0','phase1','phase2','phase3']},
            medianMs={a:median(r['milliseconds'][a] for r in rows) for a in ('hint','cold','batch','direct')},
            totalMs={a:sum(r['milliseconds'][a] for r in rows) for a in ('hint','cold','batch','direct')},
            differences=diffs,wins=sum(x<0 for x in diffs),ties=diffs.count(0),losses=sum(x>0 for x in diffs))
def run():
    cfg=load('accept-seed')
    same(cfg['plan'],stamp(plan()))
    rows,meta,events=gather(cfg)
    h=write('accept',rows)
    summary=score(cfg,rows)
    save('accept',dict(log=h,source=stamp(cfg),meta=meta,events=events,**summary))
    print(summary['groups']['all'],summary['wins'],summary['losses'],summary['medianMs'])
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:run()

