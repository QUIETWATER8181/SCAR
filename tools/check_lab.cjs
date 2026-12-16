const fs=require('fs'),{pathToFileURL}=require('url'),{chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
const browser=await chromium.launch({executablePath:process.env.SCAR_CHROMIUM||undefined,timeout:12000,headless:true})
try {
for(const [width,scheme] of [[1152,'light'],[360,'dark'],[320,'light'],[650,'dark']]){
  const p=await browser.newPage({viewport:{width,height:850},colorScheme:scheme})
  let errors=[];p.on('pageerror',e=>errors.push(e.message))
  await p.goto(pathToFileURL(require('path').resolve("demo/scar-lab.html")).href)
  if(process.env.SCAR_PREVIEW) await p.screenshot({path:require('path').join(process.env.SCAR_PREVIEW,'scar-v4-'+width+'.png'),fullPage:true})
  assert.equal(await p.locator('#decision').textContent(),'拒绝写入')
  const result=await p.evaluate(()=>{
    const q=id=>document.getElementById(id), issues=[]
    let states=0
    for(const n of Array.from({length:69},(_,i)=>72+i)){
      q('cut').value=n; q('cut').dispatchEvent(new Event('input')); q('original').click()
      for(const repair of [false,true]){
         if(repair && q('adjusted').disabled) continue
         if(repair)q('adjusted').click()
         if (document.documentElement.scrollWidth>innerWidth+1) issues.push([n,repair,'overflow'])
         const expected=n===120?'原始状态':repair?'校验通过':'拒绝写入'
         if(q('decision').textContent!==expected)issues.push([n,repair,'expected '+expected])
         const expectedOver=repair?0:Math.max(0,120-n)
         if(expectedOver && !q('note1').textContent.includes(expectedOver+' 帧')) issues.push([n,repair,'time'])
         if(n!==120 && JSON.parse(q('patch').textContent).open.frames!==n)issues.push([n,repair,'patch'])
         for(let i=0;i<3;i++){
            const a=q('bar'+i).getBoundingClientRect(), b=q('note'+i).getBoundingClientRect()
            if(Math.abs(a.top+a.bottom-b.top-b.bottom)>2) issues.push([n,i,'row alignment'])
            if(b.height>27) issues.push([n,i,'label wrapping'])
         }
         states++
      }
    }
    return {states,issues}
  })
  console.log(width,scheme,JSON.stringify(result).slice(0,300),JSON.stringify(errors))
  assert.equal(result.states,137)
  assert.deepEqual(result.issues,[])
  assert.deepEqual(errors,[])
  await p.close()
}
} finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})