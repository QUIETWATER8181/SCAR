"""Proof before linking. Match archived functions up to a port permutation and
an explicit output inversion. No imported code, strings evaluated as code or object capabilities."""
from common35 import *
from invention import compile_table,evaluate
from algebra39 import canonical,mine,harvest,representative,project
from scar_ops import universe,Book,Scope,Review,Replay,Terms,Invalid
def operation(table):
    key=canonical(index(table))
    return dict(key=key,dag=compile_table(table),table=table)
def validate_dag(d,arity):
    if type(d)!=dict or set(d)!=set(['arity','nodes','root']) or d['arity']!=arity or type(d['arity'])!=int:raise Invalid('arity')
    if len(d['nodes'])>2**arity-1:raise Invalid('length')
    for i,row in enumerate(d['nodes']):
        j,a,b=row
        if not all(type(x)==int for x in (j,a,b)) or not 0<=j<arity or not (0<=a<i+2 and 0<=b<i+2):raise Invalid('nonlocal')
    if type(d['root'])!=int or not 0<=d['root']<2+len(d['nodes']):raise Invalid('root')
def translate(table,old):
    for p in permutations(range(3)):
        for invert in (0,1):
            if all(table[i]==(old['table'][project(i,p)]^invert) for i in range(8)):
                return p,invert
    return None
def link(truth,store):
    # Confirm every replacement against the complete certified behavior. A nominal
    # hash collision or reused integer name cannot justify linking the wrong body.
    variants=mine(truth)
    if not variants:return None
    selected=None
    for v in variants:
        children=[]
        for name in ('left','right'):
            f=v[name];op=canonical(f['code'])
            relation=translate(f['bits'],store[op]) if op in store else None
            if relation:
                p,inv=relation
                children.append(dict(port=[f['coords'][i] for i in p],op=op,invert=inv,dependency=stamp(store[op])))
            else:children.append(dict(port=list(f['coords']),dag=f['dag'],invert=0))
        tree=dict(children=children,root=v['outer'])
        links=sum('op' in r for r in children)
        if selected==None or selected[0]<links:selected=links,tree
    linked=selected[1]
    if execute(linked,store)!=truth:raise Invalid('different result')
    return linked
def execute(m,store):
    validate_dag(m['root'],2)
    deps=[]
    if len(m['children'])!=2:raise Invalid('invalid graph')
    for operand in m['children']:
        if len(operand['port'])!=3 or any(type(i)!=int for i in operand['port']) or operand['invert'] not in (0,1):raise Invalid('port')
        if 'op' in operand:
            op=store.get(operand['op'])
            if op is None or stamp(op)!=operand['dependency']:raise Invalid('revoked')
            dag=op['dag']
        else:dag=operand['dag']
        validate_dag(dag,3)
        deps.append((operand['port'],dag,operand['invert']))
    if sorted(i for ports,_,_ in deps for i in ports)!=list(range(6)):raise Invalid('invalid binding')
    return [evaluate(m['root'],[evaluate(dag,unpack(project(i,ports),3))^inv for ports,dag,inv in deps]) for i in range(64)]

def run():
    logs=read('accept',load('accept')['log'])
    book=Book()
    records=[]
    total=Counter(linked=0,older=0,changed=0,returned=0,primary=0,opaque=0)
    # Take a real, previously inferred implementation rather than injecting a truth function.
    d=load('library')['library']['ink']
    old=operation(d['table'])
    same(d['program'],old['dag'])
    earlier={}
    for j,r in enumerate(logs):
        card=r['trials']['hint']['card']
        assert list(book.active)==list(card['hints'])
        truth=[v for i,v,b in card['answers']]
        assert universe().validate(r['trials']['hint']['log'],truth)
        usable={x:operation(unpack(x,8)) for x in book.active}
        if old['key'] in usable:usable[old['key']]=old
        m=link(truth,usable)
        if m:
            assert execute(m,usable)==r['truth']
            imports=[q['op'] for q in m['children'] if 'op' in q]
            total['older']+=len(imports)
            total['linked']+=bool(imports)
            total['primary']+=imports.count(old['key'])
            for k in set(imports):
                # Simulate removal and verify dependent code becomes unusable.
                reduced={a:x for a,x in usable.items() if a!=k}
                try:execute(m,reduced)
                except Invalid:total['revocationPass']+=1
                else:raise AssertionError('dependent code survived revocation')
            records.append(dict(id=j+1,keyset=book.active,imports=imports,body=m,observations=len(r['trials']['hint']['log']),fingerprint=stamp(truth)))
        else:total['opaque']+=1
        book._advance()
        book._accept(Scope('lab',j+1,'comparison','combined',6,'two-triples'),truth)
        same(book.active,r['cache'])
    assert len(records)+total['opaque']==96
    same(book.events,load('accept')['events'])
    return dict(key=old['key'],program=old,total=total,records=records,events=book.events)
if __name__=='__main__':
    assert __debug__
    result=run()
    print(result['total'],[r['id'] for r in result['records'] if result['key'] in r['imports']])
    save('link',result)

