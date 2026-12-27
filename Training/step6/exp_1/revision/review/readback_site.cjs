// Readback smoke test, legacy data and remote links never opened.
const {chromium}=require('playwright')
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url')
async function test(){
 const dir=path.join(__dirname,'readback','Training_step6_exp_1_revision','reports')
 const doc=pathToFileURL(path.join(dir,'main.html')).href
 const app=pathToFileURL(path.join(dir,'decision.html')).href
 const browser=await chromium.launch({headless:true,executablePath:path.join(process.env['ProgramFiles(x86)']||'C:/Program Files (x86)','Microsoft/Edge/Application/msedge.exe'),args:['--disable-background-networking','--disable-extensions','--disable-sync','--disable-component-update','--no-first-run']})
 const out={browser:browser.version(),errors:[],unwanted:[],checks:[]}
 try{
  for(const width of [1366,390]){
   const p=await browser.newPage({viewport:{width,height:930},locale:'zh-CN',offline:true})
   p.setDefaultTimeout(12000)
   p.on('pageerror',e=>out.errors.push(String(e)))
   p.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))out.unwanted.push(r.resourceType())})
   await p.goto(doc)
   assert.equal(await p.locator('article.sheet').count(),20)
   await p.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(x=>x.decode()))})
   const checks=[]
   for (const nr of ['01','07','10','15','17','20']){
    await p.locator('nav a[href="#s'+nr+'"]').click()
    const title=p.locator('#s'+nr+' h2')
    const pos=await title.boundingBox()
    assert.ok(pos.y>=56&&pos.y+pos.height<930)
    checks.push(await title.innerText())
   }
   await p.locator('.bar a.button').click();await p.waitForURL(app)
   await p.locator('#fill').click()
   assert.equal(await p.locator('#trial').inputValue(),'288.80')
   await p.locator('#cfg').selectOption('LoRA-08')
   assert.ok(await p.locator('#warning').isVisible())
   assert.equal(await p.locator('#trial').inputValue(),'')
   await p.locator('a[href="main.html"]').click()
   await p.waitForURL(doc);assert.equal(await p.locator('main article').count(),20)
   out.checks.push({width,chapters:checks,roundtrip:true,fill:true,change:true})
   await p.close()
  }
  assert.deepEqual(out.errors,[]);assert.deepEqual(out.unwanted,[])
  out.result='PASS'
  console.log('offline reading / switch / return',out.result,out.checks.length)
 } finally{
  fs.writeFileSync(path.join(__dirname,'readback_site.json'),JSON.stringify(out,null,2),{flag:'wx'})
  await browser.close()
 }
}
test().catch(e=>{console.error(e);process.exitCode=1})
