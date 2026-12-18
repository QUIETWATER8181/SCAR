"""Portable verifier, Python 3.11 stdlib. No external host, cloud or model invocation."""
from common35 import *
import discover35,refine35,challenge35,binding36,arity36,host36,proof37,orientation38,evolve39,accept40,dispatch41,model41,temporal42,checks42,link42
T=perf_counter()
def step(*xs):print(round(perf_counter()-T,2),*xs,flush=True)
def designs():
    if (ROOT/'SHA256.json').exists():
        for n,h in json.loads((ROOT/'SHA256.json').read_bytes()).items():assert sha((ROOT/n).read_bytes())==h,n
    for name,fn in [('discovery',discover35.design),('challenge',challenge35.plan),('binding',binding36.design),('host',host36.design),
        ('proof',proof37.design),('orientation',orientation38.plan),('evolution',evolve39.design),('accept',accept40.plan),
        ('dispatch',dispatch41.plan),('model',model41.plan),('temporal',temporal42.plan)]:
        same(fn(),load(name+'-plan'))
    step('manifests and designs')
def discovery(redo):
    d=load('discover-data');r=load('discovery');same(stamp(d),r['data'])
    logs=read('discovery',r['log'])
    if redo:same(discover35.simulate(d),logs)
    for k,x in discover35.score(d,logs).items():same(x,r[k])
    d=challenge35.dataset();r=load('challenge');same(stamp(d),r['source'])
    logs=read('challenge',r['log'])
    if redo:same(challenge35.simulate(d),logs)
    for k,x in challenge35.score(d,logs).items():same(x,r[k])
    step('discovery and independent diagnostics',len(logs))
    d=load('temporal-data');r=load('temporal');same(stamp(d),r['source'])
    logs=read('temporal',r['log'])
    if redo:same(temporal42.runset(d),logs)
    same(temporal42.score(d,logs),r['scores'])
    step('temporal composition',len(logs))
def binding(redo):
    d=load('binding-input');r=load('binding')
    same(stamp(d),r['source'])
    logs=read('binding',r['log'])
    if redo:same(binding36.simulate(d),logs)
    same(binding36.score(d,logs),r['scores'])
    # independent verification of transfer identities, legacy engine and per-task target generation
    lib=load('library')
    c=Counter()
    for k,h,i,v in read('challenge',load('challenge')['log']):
        if k=='prior' and v['rule'] and v['rule']['rel']['type']=='local':
            m=v['rule']['rel']
            if m['table']==lib['library'][h]['table']:
                same(m['program'],lib['library'][h]['program']);c[h]+=1
    for h,entry in lib['library'].items():assert c[h]==entry['votes']
    for tag in ('prior','fresh'):
        for row in d[tag]['cases']:
            h=row['domain'];p=d[tag]['public'][h]
            same(row['truth'],[challenge35.outputs(h,p,w,row['recipe']) for w in p['targets']])
    step('stage 34 matched prices and transfer',len(logs))
def real(redo):
    r=load('host');d=load('host-seed');same(r['source'],stamp(d))
    logs=read('host',r['log'])
    for k,x in host36.score(d['seed'],logs).items():same(r[k],x)
    step('variable arity and shifted contexts')
    r=load('proof');d=load('proof-seed')
    logs=read('proof',r['log'])
    if redo:same(proof37.simulate(d,original=logs),logs)
    for k,x in proof37.score(d,logs).items():same(r[k],x)
    step('positive order proof',len(logs))
    r=load('orientation');d=load('orientation-seed')
    logs=read('orientation',r['log'])
    if redo:same(orientation38.simulate(d,old=logs),logs)
    same(r['scores'],orientation38.score(d,logs))
    step('signed order proof',len(logs))
def evolution(redo):
    d=load('evolution-data');r=load('evolution');same(r['source'],stamp(d))
    logs=read('evolution',r['log'])
    if redo:same(evolve39.simulate(d),logs)
    for k,x in evolve39.score(d,logs).items():same(x,r[k])
    step('sequential archive and controls',len(logs))
def agents(redo):
    d=load('accept-seed');r=load('accept');same(r['source'],stamp(d))
    logs=read('accept',r['log'])
    for k,x in accept40.score(d,logs,redo).items():same(r[k],x)
    same(load('link'),link42.run())
    step('new paired functions, host version and link tests')
    d=load('dispatch-seed');r=load('dispatch');same(r['source'],stamp(d))
    logs=read('dispatch',r['log'])
    for k,x in dispatch41.score(d,logs,redo).items():same(r[k],x)
    step('independent pricing decisions')
    same(load('model-deck'),model41.deck())
    r=load('model');same(model41.score(read('model',r['log'])),r['scores'])
    step('model answers',576)
def value(redo):
    import value43
    d=load('value-data');r=load('value')
    same(value43.plan(),load('value-plan'));same(stamp(d),r['source'])
    records=read('value',r['log'])
    if redo:
        def plain(a):return [{k:v for k,v in row.items() if k not in ('learnMs','shadowMs')} for row in a]
        same(plain(value43.simulate(d)),plain(records))
    for k,x in value43.score(d,records).items():same(x,r[k])
    step('retention held-out',len(records))
def tests(redo):
    same(load('checks'),checks42.run())
    step('small domains, omitted-case stress and receipt checks')
if __name__=='__main__':
    assert __debug__
    blocks=dict(discovery=discovery,binding=binding,real=real,evolution=evolution,agents=agents,value=value,tests=tests)
    designs()
    if '--part' in sys.argv:blocks[sys.argv[-1]](True)
    else:
        for fun in blocks.values():fun('--full' in sys.argv)
        if (ROOT/'view42.py').is_file():
            import view42
            same(view42.PAGE.read_text(encoding='utf8'),view42.build())
    step('PASS')


