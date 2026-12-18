// Only synthetic arrays and pure decision functions. No saves, UI, remote endpoints, or products launched.
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {createRequire} from 'node:module'
import {fileURLToPath} from 'node:url'
import {stripTypeScriptTypes} from 'node:module'
import vm from 'node:vm'
import {createInterface} from 'node:readline'
const src={}
function read(k,p){
 const url=new URL(p,import.meta.url)
 const b=readFileSync(url)
 src[k]=createHash('sha256').update(b).digest('hex')
 return [url,b.toString('utf8')]
}
async function moduleTS(k,n){
 const [,s]=read(k,'../格物社AIagent开发/src/shared/'+n+'.ts')
 return import('data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(s)).toString('base64'))
}
const e=await moduleTS('export','export-queue')
const notes=await moduleTS('notes','review-notes')
const pub=await moduleTS('publish','publish-checklist')
const r=createRequire(import.meta.url)(fileURLToPath(read('rules','../英语口语练习小程序/miniprogram/utils/rules.js')[0]))
const stage=await import(read('stage','../钢铁征途/js/mode/campaign.mjs')[0])
const ctx={window:{}}
vm.runInNewContext(read('collision','../钢铁征途/js/collision.js')[1],ctx,{timeout:1500})
const col=ctx.window.TankGame.Collision
function call([op,k],x){
 if(!Array.isArray(x)||!x.length||x.length>32||!x.every(a=>a===0||a===1))throw Error('bad flags')
 const flags=x.map(Boolean)
 if(op==='boss')return r.judgeBoss({boss:{hp:k,maxHp:k},sunkThisShot:flags.map(b=>({cat:'a',pocketTag:b?'a':'b'}))}).killed
 if(op==='combo')return r.judgeMatch({matchedThisShot:flags.map((b,i)=>b?{pairId:'pair'+(i%k)}:null).filter(Boolean)}).combo
 if(op==='rhythm')return r.judgeRhythm({beat:{combo:2},balls:flags.map(b=>({alive:!b}))}).cleared
 if(op==='export')return e.queueBusy(flags.map(b=>({status:b?'rendering':'done'})))
 if(op==='notes')return notes.unresolvedNoteCount(flags.map(b=>({resolved:!b})))>0
 if(op==='publish')return pub.publishChecklist({status:{auditAt:1,sceneHash:'s',auditHash:'s',auditBlocks:0,visionAvailable:false},scene:{canvas:{duration:1,fps:30},audio:[{}],subtitles:[{}]},notes:{total:x.length,unresolved:notes.unresolvedNoteCount(flags.map(b=>({resolved:b})))}}).ready
 if(op==='stage')return stage.objectivesMet({level:{enemies:flags.map((_,i)=>({id:i})),objectives:[{kind:'destroy-all'}]},defeatedEnemies:flags.flatMap((b,i)=>b?[i]:[])})
 if(op==='wreck')return col.tankCollidesWithWreck({x:1,y:2,radius:1},flags.map((b,i)=>({wreck:b,x:i===k?8:1,y:2,radius:1})))
 throw Error('unknown host')
}

const chat=await moduleTS('chat','chat-queue')
function pulse(k,x){
 if(k==='pending')return Number(chat.shouldQueuePrompt({starting:!!x[0],running:!!x[1],sending:!!x[2]}))
 if(k==='review')return Number(notes.unresolvedNoteCount([{resolved:!!x[0]},{resolved:!!x[1]},{resolved:!!x[2]}])===1)
 if(k==='visible')return Number(r.judgeEcho({echoTarget:{lessonId:'t'},sunkThisShot:[{lessonId:x[0]?'t':'q',blank:!!x[1]}],balls:[{ghost:true,alive:!!x[2]}]}).cleared)
 if(k==='advance')return Number(r.judgeBoss({boss:{hp:x[0]?1:2,maxHp:2},sunkThisShot:[x[1],x[2]].map(b=>({cat:'C',pocketTag:b?'C':'X'}))}).killed)
 if(k==='team')return Number(stage.damageAfterDefense(x[0]?20:0,10,{sameTeam:!!x[1],friendlyFire:!!x[2]})>0)
 if(k==='enemy')return Number(stage.objectivesMet({level:{enemies:[{id:1},{id:2}],objectives:[{kind:'destroy-all'},{kind:'destroy-base'}]},defeatedEnemies:[1,2].filter(j=>x[j-1]),baseDestroyed:!!x[2]}))
 if(k==='one')return Number(e.activeJobs(x.map(v=>({status:v?'queued':'done'}))).length===1)
 if(k==='first')return Number(e.activeJob(x.map((v,i)=>({status:v?'queued':'done',draftId:i})))?.draftId===2)
 if(k==='same')return Number(r.judgeMatch({matchedThisShot:[{pairId:x[0]?'t':'c'},{pairId:x[1]?'t':x[2]?'c':'d'}]}).combo)
 throw Error('unknown primitive')
}
for await(const line of createInterface({input:process.stdin,crlfDelay:Infinity})){
 const {op,task,rows}=JSON.parse(line)
 if(op==='meta'){console.log(JSON.stringify({hashes:src,version:process.version}));continue}
 if(op!=='read'||!rows.every(w=>w.length===6&&w.every(x=>x===0||x===1)))throw Error('bad request')
 console.log(JSON.stringify(rows.map(w=>{
  let bits=task.order.map((p,j)=>w[p]^task.neg[j])
  let left=pulse(task.a,bits.slice(0,3)),right=pulse(task.b,bits.slice(3))
  return task.join[2*left+right]
 })))
}
