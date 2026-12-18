from pathlib import Path
from collections import Counter,defaultdict
from itertools import combinations,permutations,product,islice
from functools import lru_cache
from time import perf_counter
import sys,json,hashlib,math,gzip,random,secrets
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'evidence'
PREV=ROOT.parent/'SCAR-Evolution-Lab-20261218'
def wire(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def stamp(x):return sha(wire(x))
def save(k,x):(OUT/(k+'.json')).write_bytes(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False).encode()+b'\n')
def load(k):return json.loads((OUT/(k+'.json')).read_bytes())
def same(a,b):
    if stamp(a)!=stamp(b):raise AssertionError((stamp(a),stamp(b)))
def seal(k,x):
    if (OUT/(k+'.json')).exists():same(x,load(k))
    else:save(k,x)
    print(k,stamp(x),flush=True)
def write(k,rows):
    b=b''.join(wire(v)+b'\n' for v in rows)
    (OUT/(k+'.jsonl.gz')).write_bytes(gzip.compress(b,mtime=0))
    return sha(b)
def read(k,h):
    b=gzip.decompress((OUT/(k+'.jsonl.gz')).read_bytes())
    if sha(b)!=h:raise ValueError(k)
    return list(map(json.loads,b.splitlines()))
def code(*files):return {k:sha((ROOT/k).read_bytes()) for k in files}
def bits(n):return product((0,1),repeat=n)
def index(xs):return sum(b<<j for j,b in enumerate(xs))
def unpack(i,n):return tuple((i>>j)&1 for j in range(n))
def major_count(a,m):return sum(x==m for x in a)
def summary(logs):
    c=Counter()
    for x in logs:c.update(x)
    return dict(c)
SEED=351218

