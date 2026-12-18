"""The simulator owns the transition recipe. The learner has a paid word -> recent-stack channel."""
from common35 import *
from invention import active,invoke,Stop,evaluate,symmetric,compile_table

def design():
    return dict(code=code('common35.py','invention.py','discover35.py'),seed=SEED,
      prior='all 100 stage-34 new cases; repeat detection on 48 anonymous tables in two domains.',
      groups=['arbitrary','two','three','four','five','rare'],count=48,
      budget='up to 600 distinct history receipts per environment in discovery; active horizon always 16. compare to short budget 180 separately.',
      score='held target histories excluded from paid queries, hidden structure exact recovery checked by referee only. Query every action unless one nonstandard event is found. Unknown or falsified relations are not published.')
def truth(h,w,c):
    path=[0]
    for x in w:
        s=path[-1]
        path.append((s&1,s^1,s|2)[x] if h=='ppt' else s^(4,1,2)[x])
    stack=[]
    for t,x in enumerate(w,1):
        yes=(path[t-1]!=path[t]) if h=='ppt' else x!=0
        if c and t>=c['onset'] and x==c['action']:
            tag=c['mode']
            if tag=='needle':flip=t==c['onset'] and list(w)==list(c['tail'])
            else:
                v=[w[t-1-j]==k for j,k in c['conditions']]
                if tag=='learned':flip=bool(evaluate(c['program'],list(map(int,v))))
                elif tag in ('fold3','fold4'):flip=sum(v)%2==1
                elif tag=='count':flip=v[0] and w[:t-1].count(c['count'])%c['period']==c['residue']
                elif tag=='majority':flip=sum(v)>=2
                elif tag=='anon':flip=bool(c['table'][index(v)])
                else:raise ValueError(tag)
            yes=yes!=flip
        if yes:stack.append(path[t-1])
    return stack[-5:][::-1]
def labels(h,p,w,r):
    y=truth(h,w,r)
    x=0
    for a in w:x=p['graph'][x][a]
    return [p['labels'][k] for k in (y+[y[-1] if y else x]*5)[:5]]
def tableof(c):
    n=len(c['conditions'])
    def test(k):
        if c['mode']=='anon':return c['table'][k]
        if c['mode']=='majority':return int(k.bit_count()>=2)
        return k.bit_count()%2
    return [test(i) for i in range(1<<n)]
def independent(tab,n):
    return all(any(tab[x]!=tab[x^(1<<i)] for x in range(1<<n)) for i in range(n))
def prepare():
    seal('discovery-plan',design())
    if (OUT/'discover-data.json').exists():return
    meta=json.loads((PREV/'evidence/history.json').read_bytes())
    data=json.loads((PREV/'evidence/history-input.json').read_bytes())
    same(meta['source'],stamp(data))
    old=data['new']
    oldlogs=gzip.decompress((PREV/'evidence/history.jsonl.gz').read_bytes())
    same(sha(oldlogs),meta['log'])
    forecasts={(h,i):z for k,h,i,a,z in map(json.loads,oldlogs.splitlines()) if k=='new' and a=='goal'}
    for c in old['cases']:
        h=c['domain']
        same(c['truth'],[labels(h,old['public'][h],w,c['recipe']) for w in old['public'][h]['targets']])
        c['before']=forecasts[h,c['id']]['answers']
    seed=secrets.token_hex(16)
    rng=random.Random(seed)
    new={'public':{},'cases':[]}
    for h in ['ink','ppt']:
        targets=[]
        while len(targets)<12:
            w=rng.choices(range(3),k=rng.randint(12,16))
            if w not in targets and w not in old['public'][h]['targets']:targets.append(w)
        p=dict(old['public'][h],targets=targets)
        new['public'][h]=p
        for i in range(24):
            n=[rng.randint(2,5),2,3,4,5,4][i%6]
            tab=[0]*(2**n)
            if i%6==5:tab[rng.randrange(len(tab))]=1
            else:
                while not independent(tab,n):tab=rng.choices([0,1],k=len(tab))
            lag=rng.sample(range(1,16),n)
            r=dict(mode='anon',table=tab,conditions=[[v,rng.randrange(3)] for v in sorted(lag)],
                onset=rng.randint(max(8,max(lag)+1),16),action=rng.randrange(3))
            new['cases'].append(dict(recipe=r,id=len(new['cases']),group=design()['groups'][i%6],domain=h,
                truth=[labels(h,p,w,r) for w in targets]))
    seal('discover-data',dict(prior=old,new=new,seed=seed,oldHash=meta['source'],plan=stamp(design())))
class Meter:
    def __init__(self,p,read):
        self.p=p;self.read=read;self.targets=set(map(tuple,p['targets']))
        self.log={};self.invisible=0
    def get(self,w):
        if w in self.targets:return None
        if w not in self.log:
            if len(self.log)>=600:raise Stop('budget')
            self.log[w]=tuple(self.read(w))
        return self.log[w]
    def check(self,v,a):
        w=tuple(reversed(v))
        before=self.get(w)
        after=self.get(w+(a,))
        if before is None or after is None:return None
        state=0
        for x in w:state=self.p['graph'][state][x]
        pushed=(state,)+before[:4]
        if pushed==before:
            self.invisible+=1
            return None
        if after not in (pushed,before):raise Stop('append or skip violated')
        return int((after==pushed)!=bool(self.p['normal'][state][a]))
def discover(p,read,seed):
    rng=random.Random(seed)
    buyer=Meter(p,read)
    out=dict(status='NO_TRIGGER')
    try:
        v=None
        for _ in range(40):
            v=tuple(rng.choices(range(3),k=15))
            hit=[a for a in range(3) if buyer.check(v,a)==1]
            if hit:break
        if not hit:raise Stop('NO_TRIGGER')
        if len(hit)!=1:raise Stop('multiple actions')
        a=hit[0]
        q=active(15,lambda w:buyer.check(w,a),rng)
        if not any(q['table']):raise Stop('constant')
        lo=max([8]+[j+2 for j,z in q['vars']])
        starts=[]
        for t in range(lo,17):
            valid=False
            for _ in range(20):
                w=tuple(rng.choices(range(3),k=t-1))
                z=list(w)
                yes=rng.choice([i for i,v in enumerate(q['table']) if v])
                for bit,(j,value) in zip(unpack(yes,len(q['vars'])),q['vars']):
                    z[j]=value if bit else (value+rng.choice([1,2]))%3
                y=buyer.check(tuple(z),a)
                if y!=None:
                    starts.append((t,y))
                    valid=True
                    break
            if not valid:raise Stop('unreadable start')
            if y:break
        if not starts or not starts[-1][1]:raise Stop('no onset')
        rule=dict(action=a,onset=starts[-1][0],conditions=[[j+1,b] for j,b in q['vars']],mode='learned',program=q['program'])
        # Compare complete available traces, including decisions at earlier positions.
        def reproduce(w):
            state=0
            saved=[]
            for i,x in enumerate(w):
                flip=i+1>=rule['onset'] and x==a and invoke(q,w[:i][::-1])
                if bool(p['normal'][state][x])!=bool(flip):saved.append(state)
                state=p['graph'][state][x]
            return tuple(saved[-5:][::-1])
        out.update(rule=rule,table=q['table'],contrasts=q['contrasts'],starts=starts)
        if any(reproduce(w)!=y for w,y in buyer.log.items()):raise Stop('contradiction')
        # No learning after this point.
        frozen=stamp(rule)
        for j in range(30):
            x=tuple(rng.choices(range(3),k=rng.randint(8,16)))
            y=buyer.get(x)
            if y!=None and y!=reproduce(x):raise Stop('audit')
        same(frozen,stamp(rule))
        out.update(status='CANDIDATE',commit=frozen)
    except Stop as stop:out['status']=str(stop)
    return dict(**out,log=list(buyer.log.items()),invisible=buyer.invisible,calls=len(buyer.log),
        paid=sum(len(w)+5 for w in buyer.log),allowWrite=False)
def simulate(data):
    rows=[]
    for tag in ['prior','new']:
        for c in data[tag]['cases']:
            h=c['domain']
            z=discover(data[tag]['public'][h],lambda w:truth(h,w,c['recipe']),SEED+17*c['id'])
            rows.append([tag,h,c['id'],z])
    return rows
def score(data,logs):
    idx={(tag,c['domain'],c['id']):c for tag in ['prior','new'] for c in data[tag]['cases']}
    assert len(logs)==len(idx)
    rates=defaultdict(Counter);details=[]
    for tag,h,i,z in logs:
        c=idx[tag,h,i];p=data[tag]['public'][h];r=c['recipe']
        assert z['calls']==len(z['log'])<=600 and z['paid']==sum(len(w)+5 for w,y in z['log'])
        for w,y in z['log']:
            assert list(w) not in p['targets'] and list(y)==truth(h,w,r)
        admitted=z['status']=='CANDIDATE'
        exact=False
        verdict=Counter(tasks=60,runs=1,calls=z['calls'],cost=z['paid'],candidates=admitted,exact=0,wrong=0,right=0,wait=0,oldWrong=0,repaired=0,withheld=0,persist=0)
        if admitted:
            rule=z['rule']
            if r['mode'] not in ('count','needle'):
                exact=(rule['conditions']==r['conditions'] and rule['onset']==r['onset'] and rule['action']==r['action'] and z['table']==tableof(r))
            verdict['exact']=exact
            y=[labels(h,p,w,rule) for w in p['targets']]
        else:y=[[None]*5 for _ in p['targets']]
        for j,row in enumerate(c['truth']):
            for m,v in enumerate(row):
                answer=y[j][m]
                lab='wait' if answer is None else 'right' if answer==v else 'wrong'
                verdict[lab]+=1
                if 'before' in c and c['before'][j][m] not in (None,v):
                    verdict['oldWrong']+=1
                    verdict[{'wait':'withheld','right':'repaired','wrong':'persist'}[lab]]+=1
        details.append(dict(tag=tag,id=i,domain=h,group=c['group'],status=z['status'],**verdict))
        for key in (tag,tag+'-'+c['group'],tag+'-'+h):rates[key].update(verdict)
    return dict(scores=dict(rates),details=details)
def run():
    data=load('discover-data')
    same(data['plan'],stamp(design()))
    logs=simulate(data)
    d=score(data,logs)
    save('discovery',dict(log=write('discovery',logs),data=stamp(data),**d))
    for k,v in sorted(d['scores'].items()):print(k,[v[x] for x in ('runs','candidates','exact','wrong','repaired','withheld','persist')],round(v['cost']/v['runs']))
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:prepare()
    else:run()

