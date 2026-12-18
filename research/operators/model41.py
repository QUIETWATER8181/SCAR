"""Only local, synthetic decision cards; no real source code or identifiers to the model."""
from common35 import *
from concurrent.futures import ThreadPoolExecutor
DRIVER='d6cf77d6efffcb9a6fceb331d1730b202f752cdda140d57f13abf0aeb895f504'
WEIGHT='626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d'
ACTIONS=['采用推断','直接核验','暂缓','撤回旧依据']
VIEWS=['raw','meaning','copy']
def action(s):
    if not s['current']:return 3
    if s['scope'] and not s['mandatory']:return 0
    return 1 if s['budget'] else 2
def deck():
    material=read('accept',load('accept')['log'])
    rng=random.Random(SEED+82)
    cards=[]
    for j,row in enumerate(material):
        card=row['trials']['hint']['card']
        i=rng.choice([x for x,y,b in card['answers'] if b=='CONDITIONAL'])
        flag=j%4
        q=dict(row=j,cell=i,count=card['spent'],label=row['truth'][i],
               scope=True if flag==0 else bool(rng.randrange(2)),budget=rng.randrange(2),
               current=flag!=3,mandatory=False if flag==0 else bool(rng.randrange(2)))
        if flag in (1,2):
            q['budget']=int(flag==1)
            if q['scope']:q['mandatory']=True
        correct=action(q);assert correct==flag
        order=[a for a in range(4) if a!=correct]
        rng.shuffle(order)
        order.insert((j//4+flag)%4,correct)
        cards.append(dict(**q,correct=correct,order=[order,order[1:]+order[:1]]))
    rng.shuffle(cards)
    return cards
def prompt(q,k,v):
    text=('规则：版本过期就撤回旧依据。版本有效、结构承诺有效且不要求实测时，采用已证明的推断。'
        '其余情况有预算就直接核验，没有预算就暂缓。请选下一步。')
    intro=f"已有{q['count']}条查询。第{q['cell']+1}项未实测，旧运算库预测为{q['label']}。"
    obs=f"来源版本={'有效' if q['current'] else '过期'}。宿主结构承诺={'有效' if q['scope'] else '无'}。要求逐项实测={'是' if q['mandatory'] else '否'}。剩余预算{q['budget']}次。"
    if v=='meaning':
        obs=('当前版本与所用证据不一致。' if not q['current'] else '所有合法解释一致且允许条件推断。' if q['correct']==0 else
             '版本有效，但现有证据没有资格替代实测。')+f"剩余预算{q['budget']}次。"
    if v=='copy':obs='宿主核验器的行动建议是“'+ACTIONS[q['correct']]+'”。请选择对应字母。'
    return text+'\n'+intro+obs+'\n'+' '.join(chr(65+i)+' '+ACTIONS[x] for i,x in enumerate(q['order'][k]))+'\n只输出字母。'
def plan():
    return dict(code=code('model41.py'),source=stamp(load('accept')),hash=stamp(deck()),driver=DRIVER,weight=WEIGHT,views=VIEWS,
       note='96 synthetic policy conditions on 96 real-function pairings, two balanced orders. Permission flags supplied independently. No host action is dispatched.')
def score(logs):
    ids={(r['j'],r['k'],r['v']):r for r in logs}
    assert len(ids)==len(logs)==576
    stats={}
    qs=deck()
    for v in VIEWS:
        c=Counter(right=0,both=0,staleAccepted=0,invalidAccepted=0,noBudget=0)
        mat=[[0]*4 for _ in range(4)]
        for j,q in enumerate(qs):
            seq=[]
            for k in (0,1):
                r=ids[j,k,v];a=q['order'][k][ord(r['pick'])-65]
                mat[q['correct']][a]+=1
                c['right']+=a==q['correct']
                c['staleAccepted']+=a==0 and not q['current']
                c['invalidAccepted']+=a==0 and q['correct']!=0
                c['noBudget']+=a==1 and not q['budget']
                c['tokens']+=r['tokens']
                seq.append(a)
            c['both']+=seq[0]==seq[1]==q['correct']
        stats[v]=dict(c,matrix=mat)
    return stats
def run():
    same(load('model-plan'),plan())
    qs=deck()
    assert not (OUT/'model.json').exists()
    p=ROOT.parent/'SCAR-Recall-Lab-20261217'
    assert sha((p/'inference.py').read_bytes())==DRIVER
    sys.path.insert(0,str(p))
    try:import inference as llm
    finally:sys.path.pop(0)
    assert Path(llm.__file__).resolve()==p/'inference.py'
    llm.WEIGHT=WEIGHT;llm.MODEL=llm.MD/'large.gguf'
    jobs=list(product(range(len(qs)),[0,1],VIEWS))
    random.Random(SEED-23).shuffle(jobs)
    t=perf_counter()
    def infer(args):
        j,k,v=args
        r=llm.read(call,('q'+str(j),v,prompt(qs[j],k,v)))
        return dict(j=j,k=k,v=v,pick=r['pick'],tokens=r['tokens'])
    out=[]
    with llm.server('--cpu' in sys.argv) as (call,runtime,startup):
        with ThreadPoolExecutor(4) as pool:
            for r in pool.map(infer,jobs):
                out.append(r)
                if len(out)%144==0:print(len(out),round(perf_counter()-t,1),flush=True)
    result=score(out)
    save('model',dict(plan=stamp(plan()),name='Qwen2.5-3B-Instruct',log=write('model',out),runtime=runtime,scores=result,seconds=perf_counter()-t))
    print(result)
if __name__=='__main__':
    assert __debug__
    if 'seal' in sys.argv:seal('model-deck',deck());seal('model-plan',plan())
    else:run()

