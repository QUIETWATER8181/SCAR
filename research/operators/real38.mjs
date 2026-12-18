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
function newtask(d,x){
 const {kind,groups,active,quota}=d
 if(kind==='original')return call(d.task,x)
 if(kind==='exact')return e.activeJobs(x.map((b,i)=>({status:b===active[i]?'queued':'done'}))).length===quota
 if(kind==='flip')return e.queueBusy(x.map((b,i)=>({status:b===active[i]?'queued':'done'})))
 if(kind==='pose')return r.judgeBoss({boss:{hp:quota,maxHp:quota},sunkThisShot:x.map((v,i)=>({cat:'A',pocketTag:v===active[i]?'A':'B'}))}).killed
 if(kind==='twins'){const ids=x.map((b,i)=>b===active[i]?{pairId:'g'+groups[i]}:null).filter(Boolean);return r.judgeMatch({matchedThisShot:ids}).combo}
 const live=x.map((b,i)=>b===1&&active[i])
 if(kind==='aliases')return r.judgeMatch({matchedThisShot:live.map((v,i)=>v?{pairId:'tag'+groups[i]}:null).filter(Boolean)}).combo
 if(kind==='quota')return r.judgeBoss({boss:{hp:quota,maxHp:quota},sunkThisShot:live.map(v=>({cat:'a',pocketTag:v?'a':'b'}))}).killed
 if(kind==='obstacle')return col.tankCollidesWithWreck({x:1,y:1,radius:1},x.map((v,i)=>({x:active[i]?2:8,y:1,wreck:!!v,radius:1})))
 if(kind==='priority')return e.activeJob(x.map((b,i)=>({status:b===1?'queued':'done',draftId:String(groups[i])})))?.draftId==='1'
 if(kind==='review')return notes.unresolvedNoteCount(x.map((b,i)=>({resolved:!live[i]})))>0
 throw Error('not supported')
}
for await (const line of createInterface({input:process.stdin,crlfDelay:Infinity})){
 const q=JSON.parse(line)
 if(q.op==='meta'){console.log(JSON.stringify({hashes:src,version:process.version}));continue}
 if(q.op!=='read'||!q.rows.every(x=>x.length<=12&&x.length>0&&x.every(a=>[0,1].includes(a))))throw Error('menu')
 console.log(JSON.stringify(q.rows.map(x=>Number(newtask(q.task,x)))))
}
