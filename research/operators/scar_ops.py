"""Read-only study API. Only a trusted host can construct Scope, Terms and a Reader.
No product writes, external commands, function deserialization or unrestricted model input.
The book stores hints only. An independent broad proof is required for any inferred reply.
"""
from common35 import *
from dataclasses import dataclass,asdict
from algebra39 import Universe,mine,harvest,representative,run as apply_compound
from invention import compile_table,evaluate
import signed38,frontier37
class Invalid(Exception):pass
class Limited(Exception):pass
@dataclass(frozen=True)
class Scope:
    source:str
    version:int
    branch:str
    task:str
    width:int
    contract:str='direct'
    def valid(self):
        if type(self.version)!=int or self.version<=0 or type(self.width)!=int or not 1<=self.width<=12:return False
        if self.contract=='two-triples' and self.width!=6:return False
        return self.contract in ('direct','nondecreasing','unate','two-triples') and all(
          type(x)==str and x for x in (self.source,self.branch,self.task))
@dataclass(frozen=True)
class Receipt:
    scope:Scope
    id:int
    seq:int
    bit:int
    fee:int=1
@dataclass(frozen=True)
class Terms:
    cap:int
    infer:bool=False
    price:float=1.
    compute:float=0.
    mandatory:tuple=()
    def valid(self,N):
        return (type(self.cap)==int and 0<=self.cap<=N and type(self.infer)==bool and
            type(self.mandatory)==tuple and all(type(i)==int and 0<=i<N for i in self.mandatory)
            and all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in (self.price,self.compute)))
class Replay:
    """Test adapter. Keep the complete table behind the application boundary."""
    def __init__(self,scope,values):
        self.scope=scope;self.values=values
    def pin(self):return self.scope
    def get(self,x,seq):return Receipt(self.scope,x,seq,self.values[x])
@lru_cache(1)
def universe():return Universe()
class Book:
    """At most three active aliases. Only hints, never a support restriction.
    Age advances even for a failed fit. Count independent complete behavior records once."""
    def __init__(self):
        self.clock=0;self.records=[];self.events=[];self.active=()
    def _rank(self):
        counts=defaultdict(list)
        digests=set()
        for t,p,d,ops in reversed(self.records):
            if t<=self.clock-9 or d in digests:continue
            digests.add(d)
            for op in ops:counts[op].append(t)
        rank=sorted((k for k,v in counts.items() if len(v)>=2),key=lambda k:(-len(counts[k]),-counts[k][0],k))
        old=self.active;self.active=tuple(rank[:3])
        for k in sorted(set(old)^set(self.active)):
            self.events.append([self.clock,'promote' if k in self.active else 'retire',k,len(counts[k])])
    def _advance(self):
        self.clock+=1;self._rank()
    def _accept(self,pin,truth):
        if pin.contract!='two-triples' or len(truth)!=64 or any(type(b)!=int or b not in (0,1) for b in truth):raise Invalid('untyped')
        self.records=[r for r in self.records if r[1]!=pin and r[0]>self.clock-9]
        self.records.append((self.clock,pin,stamp(truth),harvest(truth)))
        self._rank()
    def revoke(self,pin):
        self.records=[r for r in self.records if r[1]!=pin]
        self._rank()
    def manifest(self):
        return [dict(id=k,program=representative(k),permission='PROBE_ORDER_ONLY') for k in self.active]

class Review:
    def __init__(self,host,scope,terms,book=None):
        if (type(scope)!=Scope or not scope.valid() or type(host.pin())!=Scope or host.pin()!=scope or
             type(terms)!=Terms or not terms.valid(1<<scope.width)):raise Invalid('scope or fee')
        self.host=host;self.scope=scope;self.terms=terms;self.book=book
        self.N=1<<scope.width
        self.seen={};self.seq=0;self.out=None;self.closed=False;self.revoked=False
    def _ready(self):
        pin=self.host.pin()
        if type(pin)!=Scope or not pin.valid() or pin!=self.scope or self.revoked:raise Invalid('stale')
    def _get(self,x):
        self._ready()
        if type(x)!=int or not 0<=x<self.N:raise Invalid('menu')
        if x in self.seen:return self.seen[x]
        if self.seq==self.terms.cap:raise Limited()
        self.seq+=1
        r=self.host.get(x,self.seq)
        self._ready()
        if (type(r)!=Receipt or type(r.scope)!=Scope or not r.scope.valid() or r.scope!=self.scope or
           type(r.seq)!=int or r.seq!=self.seq or type(r.id)!=int or r.id!=x or
           type(r.bit)!=int or r.bit not in (0,1) or type(r.fee)!=int or r.fee!=1):raise Invalid('receipt')
        self.seen[x]=r.bit
        return r.bit
    def revoke(self):
        self.revoked=True;self.out=None
        if self.book is not None:self.book.revoke(self.scope)
    def card(self):
        try:self._ready()
        except (Invalid,ValueError,OSError,TypeError,RuntimeError):
            self.revoke()
            return dict(status='RECHECK',answers=[],spent=self.seq,allowWrite=False)
        if self.out is None:return dict(status='EMPTY',answers=[],spent=self.seq,allowWrite=False)
        return json.loads(wire(self.out))
    def decide(self,ids=None):
        if self.closed:raise Invalid('one immutable review per object')
        targets=tuple(range(self.N)) if ids is None else tuple(ids)
        if any(type(x)!=int or not 0<=x<self.N for x in targets) or len(set(targets))!=len(targets):raise Invalid('target')
        self.closed=True
        hard=set(self.terms.mandatory)
        strategy=self.scope.contract
        book=self.book
        hints=() if book is None else tuple(book.active)
        if book is not None:book._advance()
        proof=None;route='DIRECT';program=None;eligible=None
        pred=[None]*self.N
        try:
            self._ready()
            for x in targets:
                if x in hard and self.seq<self.terms.cap:self._get(x)
            left=len(targets)-len(self.seen)
            # Necessary price screen only. The host can always forbid induction.
            if (not self.terms.infer or left*self.terms.price<=self.terms.compute or
                    left<=(24 if strategy=='two-triples' else 2*self.scope.width)):
                strategy='direct'
            if strategy=='two-triples':
                u=universe()
                s=u.all
                for x,v in self.seen.items():s=u.refine(s,x,v)
                hint=u.prior(tuple(sorted(hints)))
                while s and self.seq<self.terms.cap:
                    q=u.choose(s,s&hint)
                    if q==None:break
                    v=self._get(q)
                    s=u.refine(s,q,v)
                if s:
                    pred=u.common(s)
                    if None not in pred:
                        if not u.validate(list(self.seen.items()),pred):raise Invalid('proof')
                        factors=mine(pred)
                        if factors:
                            program=factors[0]
                            if any(apply_compound(program,i)!=y for i,y in enumerate(pred)):raise Invalid('compilation')
                        else:program=compile_table(pred)
                        proof=stamp([asdict(self.scope),list(self.seen.items()),pred])
                        eligible=pred
                        route='PROVED'
                    else:route='PARTIAL'
                else:route='CONFLICT'
            if strategy in ('nondecreasing','unate'):
                f=frontier37 if strategy=='nondecreasing' else signed38
                mode='guided' if strategy=='nondecreasing' else 'intervene'
                z=f.run(self.scope.width,self._get,mode,cap=self.terms.cap-self.seq,seed=SEED)
                if z['status']=='CONFLICT':route='CONFLICT'
                else:
                    program=z['op'] if strategy=='nondecreasing' else z['program']
                    if strategy=='nondecreasing':
                        if not f.check(program,z['log'],False):raise Invalid('incomplete')
                        pred=[f.apply(program,i) for i in range(self.N)]
                    else:
                        same(f.proof(self.scope.width,z['log']),program)
                        pred=f.expand(program)
                    route='PROVED' if None not in pred else 'PARTIAL'
                    proof=stamp([asdict(self.scope),z['log'],program])
            # No direct record, including mandatory evidence, can contradict the proposal.
            if any(pred[x]!=None and pred[x]!=v for x,v in self.seen.items()):route='CONFLICT'
            if route=='CONFLICT':
                pred=[None]*self.N;program=proof=eligible=None
            for x in targets:
                if x not in self.seen and (pred[x]==None or x in hard) and self.seq<self.terms.cap:self._get(x)
            self._ready()
            if book is not None and eligible is not None:book._accept(self.scope,eligible)
            answers=[]
            for x in targets:
                y=self.seen.get(x,None if x in hard else pred[x])
                answers.append([x,y,'MEASURED' if x in self.seen else 'DEFER' if y==None else 'CONDITIONAL'])
            self.out=dict(status=route,answers=answers,proof=proof,spent=self.seq,observed=len(self.seen),
                program=program,allowWrite=False,hints=hints,scope=stamp(asdict(self.scope)),remaining=self.terms.cap-self.seq)
        except (Invalid,ValueError,LookupError,OSError,TypeError,RuntimeError,AssertionError,Limited):
            self.revoke()
        return self.card()
def demo():
    records=load('evolution-data')['episodes'][0]['rounds']
    book=Book()
    for row in records[:8]:
        pin=Scope('teaching',row['id']+1,'lab','boolean-table',6,'two-triples')
        api=Review(Replay(pin,row['values']),pin,Terms(64,True),book)
        c=api.decide()
        assert [x[1] for x in c['answers']]==row['values']
        print(row['id']+1,c['status'],c['spent'],list(book.active))
if __name__=='__main__':demo()

