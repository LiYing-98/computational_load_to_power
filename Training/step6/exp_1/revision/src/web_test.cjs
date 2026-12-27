/* Self-contained headless browser regression. Only the locally built page may load. */
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {pathToFileURL}=require('node:url')
const root=path.resolve(process.env.EXR_OUT||path.resolve(__dirname,'..'))
const doc=path.resolve(root,'reports/decision.html')
const name=process.argv[2]||'ui'
if(!/^[a-z0-9_]+$/.test(name))throw new Error('invalid output name')
const dir=path.join(root,'tests',name)
fs.mkdirSync(dir)
const edge=path.join(process.env['ProgramFiles(x86)']||'C:/Program Files (x86)','Microsoft/Edge/Application/msedge.exe')
const bin=process.env.EXR_BROWSER||(fs.existsSync(edge)?edge:undefined)
async function run(){
 const browser=await chromium.launch({headless:true,executablePath:bin,args:['--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--disable-component-update']})
 const errors=[],requests=[],audit=[]
 // Capture a single-frame rendering. Restore the tested viewport before doing any further work.
 const capture=async(key,page)=>{
   const size=page.viewportSize(),full=await page.evaluate(()=>document.documentElement.scrollHeight)
   try{
     await page.setViewportSize({width:size.width,height:full})
     await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))))
     assert.ok(await page.evaluate(()=>document.documentElement.scrollHeight<=window.innerHeight))
     await page.screenshot({path:path.join(dir,key+'.png'),animations:'disabled',caret:'hide'})
   }finally{
     await page.setViewportSize(size)
     await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))))
   }
 }
 try{
   for(const width of [1366,390]){
     const phone=width===390
     const page=await browser.newPage({viewport:{width,height:phone?844:934},locale:'zh-CN',offline:true})
     page.setDefaultTimeout(7000)
     page.on('pageerror',e=>errors.push(String(e)))
     page.on('request',q=>{if(!q.url().startsWith('file:'))requests.push(q.resourceType())})
     const el=k=>page.locator('#'+k),text=async k=>el(k).innerText(),fill=async(k,v)=>el(k).fill(v),choose=async v=>el('cfg').selectOption(v)
     const check=async(label)=>{
       const row=await page.evaluate(()=>{
         const t=id=>document.getElementById(id).textContent.trim()
         const input=id=>document.getElementById(id).value
         return {cfg:input('cfg'),jobs:input('jobs'),limit:input('limit'),trial:input('trial'),time:input('time'),u:input('u'),
           warning:t('warning'),code:document.getElementById('warning').dataset.code||null,safe:t('safe'),known:t('known'),energy:t('energy'),
           outcome:t('outcome'),supply:t('power'),tolerance:t('tol'),overflow:document.documentElement.scrollWidth-window.innerWidth,
           invalid:!document.getElementById('invalid').hidden}
       })
       audit.push({label,width,...row})
       assert.ok(row.overflow<=1,label+' horizontal overflow '+row.overflow)
       return row
     }
     await page.goto(pathToFileURL(doc).href);await page.evaluate(()=>document.fonts.ready)
     assert.match(await text('safe'),/288\.80/)
     assert.match(await text('theory'),/288\.81/)
     assert.equal(await el('warning').isVisible(),false)
     assert.equal(await el('trial').inputValue(),'');assert.equal(await el('u').inputValue(),'')
     await check('initial');await capture(phone?'mobile':'desktop',page)
     await el('fill').click()
     assert.equal(await el('trial').inputValue(),'288.80');assert.match(await text('outcome'),/满足预算/)
     await check('returned')
     await fill('trial','288.81');assert.match(await text('outcome'),/超出预算/);await check('cent_above')
     await fill('trial','288.8084549983685');assert.match(await text('outcome'),/满足预算/)
     await fill('trial','288.808454998368500001');assert.match(await text('outcome'),/超出预算/);await check('decimal_above')
     await page.locator('button[data-jobs="9"]').click();assert.equal(await el('jobs').inputValue(),'9')
     assert.match(await text('safe'),/622\.14/);await el('fill').click();assert.match(await text('outcome'),/共 9 台/);await check('adjacent_9')
     await page.locator('button[data-jobs="10"]').click();await page.locator('button[data-jobs="11"]').click()
     assert.match(await text('safe'),/16\.08/);await check('adjacent_11')
     await fill('g','30');await fill('c','10')
     assert.ok(await el('fill').isDisabled());assert.match(await text('safe'),/不足/);assert.match(await text('tol'),/50\.00/);await check('negative')
     await el('reset').click()
     await fill('limit','27.111915450016315');assert.match(await text('safe'),/^0\.00/);assert.ok(await el('fill').isEnabled())
     await el('fill').click();assert.match(await text('outcome'),/满足预算/);await check('exact_zero')
     await fill('jobs','0');assert.ok(await el('invalid').isVisible());assert.ok(!(await el('results').isVisible()));await check('invalid_hidden')
     await el('reset').click();await fill('time','0.25');assert.match(await text('energy'),/6\.7780/);await check('occupancy')
     await el('uExample').click();assert.match(await text('power'),/30\.193015/);assert.match(await text('power'),/29\.830714/)
     await check('three_psu')
     if(!phone)await capture('comparison',page)
     await el('count').selectOption('2');assert.match(await text('power'),/未知/);await check('six_psu')
     await el('fill').click();await choose('LoRA-02');await fill('jobs','2')
     assert.equal(await el('trial').inputValue(),'');assert.equal(await el('u').inputValue(),'')
     assert.ok(await el('warning').isVisible());assert.match(await text('warning'),/5 次全部取消/)
     assert.match(await text('warning'),/2 个作业/);assert.ok(!(await el('supplyControls').isVisible()))
     assert.equal((await check('two_by_two')).code,'NO_COMPLETED_RUN')
     await capture(phone?'mobile_warning':'warning',page)
     await choose('LoRA-04');await fill('jobs','1');assert.equal(await text('warning'),'');assert.ok(!(await el('warning').isVisible()))
     assert.match(await text('nodes'),/^4 /);await check('four_cleared')
     await choose('LoRA-08');await fill('jobs','2');assert.match(await text('warning'),/6 次全部取消/);assert.match(await text('nodes'),/^16 /)
     await check('two_by_eight')
     await choose('LoRA-16');await fill('jobs','1');assert.ok(!(await el('warning').isVisible()));assert.match(await text('nodes'),/^16 /)
     await check('sixteen_cleared')
     await choose('LoRA-08');await choose('SD-01');assert.equal((await check('sd_cleared')).code,null)
     await el('reset').click();assert.equal((await check('reset')).trial,'')
     await page.close()
   }
   assert.deepEqual(errors,[]);assert.deepEqual(requests,[])
   console.log('Browser PASS',browser.version(),audit.length)
 }finally{
   fs.writeFileSync(path.join(dir,'interactions.json'),JSON.stringify({version:browser.version(),engine:bin?path.basename(bin):'Chromium',
     page:crypto.createHash('sha256').update(fs.readFileSync(doc)).digest('hex'),steps:audit.length,errors,requests,audit},null,2))
   await browser.close()
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})
