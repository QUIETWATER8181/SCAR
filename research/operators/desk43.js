const $=n=>document.getElementById(n),v=n=>Number($(n).value),fmt=x=>Number(x.toFixed(2)).toLocaleString('zh-CN'),pct=x=>fmt(x*100)+'%'
const titles=['01　发现新运算','02　演化时间线','03　跨时间验证','04　迁移与保留','05　能力边界','06　调用决策']
document.querySelector('nav').innerHTML=titles.map((x,i)=>`<button onclick="tab(${i})">${x}</button>`).join('')
function tab(n){document.querySelectorAll('nav button').forEach((b,i)=>{b.classList.toggle('on',i===n);b.setAttribute('aria-pressed',i===n)});document.querySelectorAll('section').forEach((s,i)=>s.hidden=i!==n)}
const metrics=items=>'<div class="metrics">'+items.map(([s,n])=>`<div class="metric"><small>${s}</small><strong>${n}</strong></div>`).join('')+'</div>'
function table(head,rows,focus=-1){return '<div class="wrap"><table><thead><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map((r,i)=>'<tr class="'+(i===focus?'good':'')+'">'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
function options(id,items){$(id).innerHTML=items.map((x,i)=>`<option value="${i}">${x}</option>`).join('')}
function bar(label,n,max,red=false){return `<div class="split"><span>${label}</span><b>${fmt(n)}</b></div><div class="rail"><span class="${red?'second':''}" style="width:${100*n/max}%"></span></div>`}
const bitText=b=>b?'反转':'保持'
let flags=[1,1,0]
function evaluate(p,b){let j=p.root;while(j>=2){const [x,l,r]=p.nodes[j-2];j=b[x]?r:l}return j}
function toggle(i){flags[i]^=1;replay()}
options('case',D.sample.map(s=>(s.h==='ink'?'墨绘':'PPT')+' · 合成撤销环境 '+s.i))
function replay(){
 const x=D.sample[v('case')],r=x.rule,pg=r.rel.program
 $('conditions').innerHTML=`<p class="mini">从第 ${r.onset} 步起，当前动作为 ${r.action} 时，检查这三项</p>`+r.rel.vars.map(([lag,s],i)=>`<div class="switch"><span><b>${'ABC'[i]}</b>　前 ${lag+1} 步的动作是 ${s}</span><button aria-pressed="${!!flags[i]}" class="${flags[i]?'on':''}" onclick="toggle(${i})">${flags[i]?'成立':'不成立'}</button></div>`).join('')
 let a=flags[0]^flags[1]^flags[2],b=evaluate(pg,flags)
 $('result').innerHTML=`<div class="choices"><div class="choice"><small>旧 · 连续异或</small><strong>${bitText(a)}</strong></div><div class="choice"><small>新 · 学得运算</small><strong>${bitText(b)}</strong></div></div><p>${a===b?'两条规则目前一致。试试让一项或两项成立。':'这一组合能区分新旧规则，旧解释在这里失效。'}</p>`
 $('table').innerHTML=table(['A','B','C','旧规则','学得运算'],Array.from({length:8},(_,i)=>{let t=[i&1,i>>1&1,i>>2&1];return [...t,bitText(t[0]^t[1]^t[2]),bitText(evaluate(pg,t))]}),flags[0]+flags[1]*2+flags[2]*4)
 $('proof').innerHTML=metrics([['发现时的回执',x.calls],['名义费用',fmt(x.paid)],['判断节点',pg.nodes.length]])+`<div class="note">第 ${x.contrast[0].calls} 条回执时，程序已找出一个只改一处就能改变结果的对照。原来的日常预算只有 180 点，发现费用要另计。</div>`
}
$('case').onchange=replay
function go(n){$('epoch').value=n;phase()}
function phase(){
 let t=v('epoch'),r=D.lifecycle[t-1]
 $('track').innerHTML=D.lifecycle.map((x,i)=>`<button aria-label="第 ${i+1} 轮" title="第 ${i+1} 轮" class="${i+1===t?'current':x.imports.includes(23)?'used':x.active.includes(23)?'kept':''}" onclick="go(${i+1})"></button>`).join('')
 $('stepName').textContent='第 '+t+' 轮　/　96'
 const status=r.imports.includes(23)?'调用了旧运算':r.active.includes(23)?'本轮可用但未链接':r.after.includes(23)?'本轮结束后获得资格':'本轮未启用'
 $('record').innerHTML='<div class="tag">本轮记录</div><h2>'+status+'</h2>'+metrics([['直接观测',r.calls],['条件推断',64-r.calls],['不用旧库',r.cold]])+
 '<p>本轮开始时　'+(r.active.map(j=>`<span class="chip">${j}</span>`).join('')||'空库')+'</p><p>本轮结束时　'+(r.after.map(j=>`<span class="chip">${j}</span>`).join('')||'空库')+'</p>'+
 '<div class="note">确认整个判断表后才允许链接旧实现。编号 23 的历史实现共被链接 30 次，涉及 24 个任务。失去依赖后，旧的链接结果必须重新检查。</div>'
 $('answers').innerHTML=r.values.map((y,i)=>`<div title="输入 ${i}，输出 ${y}" class="${r.measured.includes(i)?'real':'conditional'}">${y}</div>`).join('')
}
$('epoch').oninput=phase
options('clockcase',D.time.map(x=>(x.kind==='prior'?'两种运算交替 · ':'第 22 步起突变 · ')+x.h+' '+x.number))
function time(){
 const c=D.time[v('clockcase')],step=v('timepoint')
 const actual=k=>c.kind==='prior'?((k-16)%2?c.second:c.first):(k>=22?c.second:c.first)
 const forecast=k=>(k-16)%c.p?c.second:c.first
 $('clockInfo').innerHTML=`<div class="strip">保持局部条件 ${c.q.join('、')} 不变。第 16 至 21 步的观测支持周期 ${c.p}。</div><div class="steps">`+Array.from({length:15},(_,i)=>`<span title="第 ${i+16} 步" class="${i+16===step?'alert':''}">${actual(i+16)}</span>`).join('')+'</div><small>按时间列出真实的局部开关。1 代表反转，0 代表保持。</small>'
 $('timeLabel').textContent=step
 $('clockOut').innerHTML=table(['只沿用第 16 步','周期外推','实际开关'],[[bitText(c.first),bitText(forecast(step)),bitText(actual(step))]])+'<div class="note">'+(actual(step)===forecast(step)?'此时符合。这里没有独立的周期保证，所以系统不会直接采用外推结论。':'已出现冲突。即使在前六步完全一致，也不能把相同模式无限延长。')+'</div>'
 $('temporal').innerHTML=table(['规则组','操作串','旧错','外推错','暂缓'],['prior','periodic','late'].map((k,i)=>{const r=D.timing[k];return [['旧错例','有周期承诺','延迟突变'][i],fmt(r.items),fmt(r.oldWrong),fmt(r.rawWrong),fmt(r.wait)]}),1)+'<small>旧错、外推错按完整的最近五次撤销回执评分。最后一列表示施加适用范围后不发布的项数。</small>'
}
$('timepoint').oninput=time;$('clockcase').onchange=time
function reuse(){
 let c=D.binding[$('bound').value]
 $('reuse').innerHTML=table(['策略','正确','错误','暂缓','总损失'],['old','add','replace','direct'].map((a,i)=>{let b=c[a];return [['沿用旧库','加入新运算','只用新运算','只报实测'][i],fmt(b.right),b.wrong,b.wait,fmt(b.loss)]}),1)+`<div class="note">加入新运算后，原来 ${c.add.oldWrong} 个错答中，${c.add.correctByProbe} 个直接纠正、${c.add.correctByRule} 个推断纠正、${c.add.lost} 个暂缓、${c.add.remaining} 个仍错。另有 ${c.add.newErrors} 个新错误。</div><small>每环境 180 点，上表按误判 40、暂缓 6 加取证费。只用新运算仍可直接核验目标。</small>`
 let a=D.retention.all
 $('library').innerHTML='<h3>144 个新组合任务</h3>'+table(['旧库的权限','查询数','错答'],['cold','hint','trust','scoped'].map((k,i)=>[['不用','只排选问顺序','只相信旧库','宿主另有保证'][i],fmt(a[k].paid),a[k].wrong]),1)+'<p class="mini">每轮需回答 64 项。直接相信旧库会漏掉新机制。独立保证只在确实获得额外结构信息的任务中有效。</p>'
 let r=D.retention_cost.all
 $('retention').innerHTML='<h3>192 个留出任务 · 保留策略</h3>'+table(['存什么','查询数','名义成本'],['none','locked','recent','frequent','renew','adaptive'].map((k,i)=>[['不保留','首批固定','近期优先','长期高频','9 轮内重复','按过往收益选'][i],fmt(r[k].calls),fmt(r[k].cost)]),2)+'<small>名义成本每次入库另收 1 点、每轮每项占用收 0.1 点。未折算后台重算耗时。近期策略在这批总成本最低，任务分散时不保留更好。</small>'
}
$('bound').onchange=reuse
function limits(){
 let k=$('perm').value,r=D.order[k]
 $('boundary').innerHTML=table(['方法','查询','错答','暂缓'],['random','intervene','capped'].map((a,i)=>[['随机检查','成对找方向','每组限 180'][i],fmt(r[a].calls),fmt(r[a].wrong),fmt(r[a].wait)]),k==='negative'?-1:1)+'<div class="note">'+(k==='negative'?'“恰好几项”存在方向反转。原假设不适用，不能使用条件证明。':'每个输入位的影响方向在全部情境下不变，程序自行找出方向。在这个前提下，可以由部分回执约束其他输入。')+'</div>'
 $('stress').innerHTML='<p>在原 8 个优先级配置上，错误套用全正向假设会错 '+fmt(D.proof.outside.guided.wrong)+' 项。放宽到每个位方向各自固定，使用 '+fmt(D.order.old.intervene.calls)+' 条回执即可验证全部 '+fmt(D.order.old.intervene.total)+' 项。</p><div class="note">结构承诺必须独立提供。真实函数的全部结果只用于评分，不能倒过来当作事前许可。</div>'
}
$('perm').onchange=limits
function price(){
 let lag=v('price')
 $('priceTag').textContent=lag+' 毫秒'
 let scores=['batch','direct','cold','hint'].map((a,i)=>{
 let d=D.prices[a],usable=i===0?$('bulk').checked:i===1||($('license').checked&&!$('mandatory').checked)
 return [ ['批量调用','逐项调用','从头归纳','旧库辅助'][i],fmt(d.cpu),fmt(d.calls),usable?d.cpu+d.calls*lag:Infinity]})
 let win=scores.reduce((x,z,i)=>z[3]<scores[x][3]?i:x,1)
 $('route').innerHTML=table(['路线','本地毫秒','调用次数','预计毫秒'],scores.map(([a,b,c,x])=>[a,b,c,isFinite(x)?fmt(x):'不可用']),win)+'<div class="soft">当前选择　<b>'+scores[win][0]+'</b></div><p class="minor">按 96 组本地实测均值加模拟等待，假定旧库已有可用项。不同机器、批量接口和任务会改变结论。</p>'
 $('llm').innerHTML=['raw','meaning','copy'].map((k,i)=>bar(['原始证据','证据摘要','明示决定'][i]+' · 正确 / 192',D.ai[k].right,192)).join('')+'<div class="note">Qwen2.5-3B-Instruct 只选一个字母。原始组有 '+D.ai.raw.noBudget+' 次预算不足仍要求查询，给出决定后也有 '+(192-D.ai.copy.right)+' 次选错。所有条件和预算仍需程序核对。</div>'
}
for(let k of ['price','bulk','license','mandatory'])$(k).oninput=price
tab(0);replay();phase();time();reuse();limits();price()

