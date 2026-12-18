from view43 import *
import tempfile,subprocess,re
TEST=r"""
(()=>{let n=0
function check(x){if(!x)throw Error(String(n));n++}
try{
for(let j=0;j<6;j++){
 document.querySelectorAll('nav button')[j].click()
 check(!document.querySelectorAll('section')[j].hidden)
 check(document.documentElement.scrollWidth<=innerWidth)
 check(![...document.querySelectorAll('main *')].find(e=>e instanceof HTMLElement&&e.tagName!=='SELECT'&&e.clientWidth>20&&e.scrollWidth>e.clientWidth+3))
}
for(let j=0;j<4;j++){
 $('case').value=j
 for(let i=0;i<8;i++){flags=[i&1,i>>1&1,i>>2&1];replay();check(evaluate(D.sample[j].rule.rel.program,flags)===Number(flags.reduce((a,b)=>a+b)>=2))}
}
for(let i=1;i<=96;i++){go(i);check($('answers').children.length===64);check($('answers').querySelectorAll('.real').length===D.lifecycle[i-1].calls)}
for(let id of ['clockcase','bound','perm']){
 for(let opt of $(id).options){$(id).value=opt.value;$(id).onchange();check(!document.querySelector('main').textContent.includes('undefined'))}
 $(id).selectedIndex=0;$(id).onchange()
}
for(let p of [0,10,150]){
 $('price').value=p;price();check($('route').querySelector('.good').textContent.includes(p===0?'逐项':p===10?'从头':'旧库'))
}
$('mandatory').checked=true;price();check($('route').querySelector('.good').textContent.includes('逐项'))
$('bulk').checked=true;price();check($('route').querySelector('.good').textContent.includes('批量'))
$('case').value=0;flags=[1,1,0];replay();go(7);tab(VARIANT)
document.body.dataset.test=n
}catch(e){document.body.dataset.test='FAIL '+e.message}
})()
"""
def run():
    assert PAGE.read_text(encoding='utf8')==build()
    browser=next(p for p in [Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')] if p.exists())
    with tempfile.TemporaryDirectory(prefix='scar43-web-') as tmp:
        dest=Path(tmp)/'test.html'
        for w,v in [(1280,0),(500,1),(1280,5)]:
            s=build().replace('</body>','<script>'+TEST.replace('VARIANT',str(v))+'</script></body>')
            if w==500:s=s.replace('</head>','<style>body{width:360px}</style></head>')
            dest.write_text(s,encoding='utf8')
            args=[str(browser),'--headless','--no-first-run','--no-default-browser-check','--disable-extensions',
                 '--disable-sync','--disable-gpu','--no-proxy-server','--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND',
                 '--user-data-dir='+str(Path(tmp)/'profile'),'--window-size='+str(w)+',1250','--dump-dom',
                 '--screenshot='+str(ROOT/f'preview-{v}-{w}.png'),dest.as_uri()]
            result=subprocess.run(args,capture_output=True,check=True,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            m=re.search(rb'data-test="([^"]+)"',result.stdout)
            print(w,v,m[1] if m else 'no output',flush=True)
            assert m and m[1].isdigit()
if __name__=='__main__':run()


