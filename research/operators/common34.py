from pathlib import Path
from itertools import product,combinations
from collections import defaultdict,Counter,deque
from functools import lru_cache
from time import perf_counter
import sys,math,hashlib,gzip,json,random,secrets
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'evidence'
PREV=ROOT.parent/'SCAR-Induction-Lab-20261218'
SEED=341218
def wire(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def stamp(x):return sha(wire(x))
def code(*fs):return {n:sha((ROOT/n).read_bytes()) for n in fs}
def save(name,x):(OUT/(name+'.json')).write_bytes(json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n')
def load(name):return json.loads((OUT/(name+'.json')).read_bytes())
def same(a,b):
    if stamp(a)!=stamp(b):raise AssertionError((stamp(a),stamp(b)))
def seal(name,x):
    if (OUT/(name+'.json')).exists():same(load(name),x)
    else:save(name,x)
    print(name,stamp(x),flush=True)
def write(name,items):
    raw=b''.join(wire(i)+b'\n' for i in items)
    (OUT/(name+'.jsonl.gz')).write_bytes(gzip.compress(raw,mtime=0))
    return sha(raw)
def read(name,h):
    raw=gzip.decompress((OUT/(name+'.jsonl.gz')).read_bytes())
    if sha(raw)!=h:raise ValueError('changed evidence '+name)
    return list(map(json.loads,raw.splitlines()))
def canonical(items):return sorted(set(map(tuple,items)),key=lambda w:(len(w),w))
def walk(machine,w,start=0):
    for x in w:start=machine['next'][start][x]
    return start
def predict(machine,w,start=0):return machine['out'][walk(machine,w,start)]
def alphabet(machine):return range(len(machine['next'][0]))
def minimize(m):
    """Partition refinement on an independent complete reference graph."""
    def rank(seq):
        d={}
        return [d.setdefault(x,len(d)) for x in seq]
    c=rank(m['out'])
    while True:
        nxt=rank([(y,tuple(c[t] for t in row)) for y,row in zip(m['out'],m['next'])])
        if nxt==c:break
        c=nxt
    reps=[c.index(j) for j in range(max(c)+1)]
    return dict(out=[m['out'][r] for r in reps],next=[[c[t] for t in m['next'][r]] for r in reps])
def separate(m,h,s=0,t=0):
    """Independent scoring only; not callable by the actor."""
    q=deque([(s,t,())]);seen={(s,t)}
    while q:
        a,b,w=q.popleft()
        if m['out'][a]!=h['out'][b]:return w
        for x in alphabet(m):
            u,v=m['next'][a][x],h['next'][b][x]
            if (u,v) not in seen:q.append((u,v,w+(x,)));seen.add((u,v))
    return None

