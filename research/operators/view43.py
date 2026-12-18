from common35 import *
from invention import evaluate
from algebra39 import project
PAGE=ROOT/'SCAR认知运算实验台.html'
def data():
    r=load('challenge')
    logs=read('challenge',r['log'])
    sample=[]
    for t,h,i,z in logs:
        if t=='prior' and i in (35,36,82,83):
            sample.append(dict(h=h,i=i,rule=z['rule'],contrast=z['contrasts'],calls=z['calls'],paid=z['paid']))
    a=load('accept')
    pkg=load('link')
    rows=[]
    for j,entry in enumerate(read('accept',a['log'])):
        r=pkg['records'][j];assert r['id']==j+1
        t=entry['trials']['hint']
        rows.append(dict(active=list(t['card']['hints']),after=entry['cache'],imports=r['imports'],calls=len(t['log']),
          measured=[i for i,b in t['log']],values=entry['truth'],cold=len(entry['trials']['cold']['log'])))
    time=load('temporal')
    periods=[]
    for s,v in zip(load('temporal-data')['cases'],read('temporal',time['log'])):
        if s['kind'] not in ('prior','late'):continue
        if len(periods)>=10:break
        r=s['rule'];m=v['model'];frozen=v['initial']['rel']['program']
        m0=[evaluate(frozen,unpack(i,frozen['arity'])) for i in range(1<<frozen['arity'])]
        m1=r['table'] if s['kind']=='prior' else r['tables'][1]
        ix=next(i for i,j in enumerate(m1) if j!=m0[i])
        assert all((m0[i]==r['tables'][0][i] if s['kind']=='late' else m0[i]==r['table'][-i-1]) for i in range(len(m0)))
        periods.append(dict(kind=s['kind'],number=s['id'],h=s['h'],q=unpack(ix,frozen['arity']),first=m0[ix],second=m1[ix],p=m['periods'][0]))
    return dict(sample=sample,lifecycle=rows,events=pkg['events'],time=periods,binding=load('binding')['scores'],
       timing=time['scores'],retention=load('evolution')['scores'],prices=load('dispatch')['calibration'],
       ai=load('model')['scores'],proof=load('proof')['scores'],order=load('orientation')['scores'],
       retention_cost=load('value')['scores'] if (OUT/'value.json').exists() else None)
def build():
    return (ROOT/'desk43.in').read_text(encoding='utf8').replace('/*DATA*/',wire(data()).decode().replace('</','<\\/')).replace('/*APP*/',(ROOT/'desk43.js').read_text(encoding='utf8'))
if __name__=='__main__':PAGE.write_bytes(build().encode())

