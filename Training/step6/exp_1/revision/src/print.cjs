/* Render the same 20-section local report in a network-disabled browser context. */
const {chromium}=require('playwright')
const fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path')
const assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url')
const home=path.resolve(__dirname,'..'),doc=path.join(home,'reports','main.html')
const edge=path.join(process.env['ProgramFiles(x86)']||'C:/Program Files (x86)','Microsoft/Edge/Application/msedge.exe')
const bin=process.env.EXR_BROWSER||(fs.existsSync(edge)?edge:undefined)
const hash=n=>crypto.createHash('sha256').update(fs.readFileSync(n)).digest('hex')
const preview=process.argv.includes('--inspect')
const target=preview?path.join(home,'.runtime','layout'):path.join(home,'reports')
const out=path.join(target,'main.pdf')
const log=preview?path.join(target,'check.json'):path.join(home,'tests','print.json')
fs.mkdirSync(target,{recursive:true})
if(!preview&&[out,log].some(n=>fs.existsSync(n)))throw new Error('Use a fresh publication copy to regenerate the print edition.')
async function run(){
 const browser=await chromium.launch({executablePath:bin,headless:true,args:['--disable-extensions','--no-first-run','--disable-background-networking','--disable-sync','--disable-component-update']})
 const errors=[],requests=[],sizes=[]
 try{
   const page=await browser.newPage({viewport:{width:1380,height:980},offline:true,locale:'zh-CN'})
   page.on('pageerror',e=>errors.push(String(e)))
   page.on('request',q=>{if(!q.url().startsWith('file:')&&!q.url().startsWith('data:'))requests.push(q.resourceType())})
   await page.goto(pathToFileURL(doc).href)
   await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()))})
   for(const width of [1380,1024,768,390,360]){
      await page.setViewportSize({width,height:width>800?980:864})
      const size=await page.evaluate(()=>{
        const nav=document.querySelector('nav'),imgs=[...document.images]
        return {width:window.innerWidth,overflow:document.documentElement.scrollWidth-window.innerWidth,nav_horizontal:nav.scrollWidth-nav.clientWidth,
           sheets:document.querySelectorAll('.sheet').length,tables:document.querySelectorAll('table').length,
           figures:imgs.filter(i=>i.naturalWidth>500).length,
           internalLinks:[...document.links].filter(a=>a.getAttribute('href').startsWith('#')&&!document.querySelector(a.getAttribute('href'))).length,
           tableScrollers:[...document.querySelectorAll('.scroll')].filter(i=>i.scrollWidth>i.clientWidth+1).length}
      })
      sizes.push(size)
      if(preview&&(width===1380||width===390))await page.screenshot({path:path.join(target,'screen'+width+'.png')})
   }
   await page.setViewportSize({width:795,height:1123})
   await page.emulateMedia({media:'print'})
   const checks=await page.evaluate(()=>{
     // No embedded local filesystem location is allowed in a distributed PDF.
     for(const a of document.querySelectorAll('a'))if(a.href.startsWith('file:'))a.removeAttribute('href')
     function rec(q){return q.getBoundingClientRect()}
     return [...document.querySelectorAll('.sheet')].map((s,i)=>{
       const b=s.querySelector('.body'),f=s.querySelector('footer'),r=s.querySelector('.refs'),st=getComputedStyle(s)
       const bottom=rec(s).bottom-parseFloat(st.paddingBottom)
       return {number:i+1,title:s.querySelector('h2').textContent,spare:Math.round(rec(r).top-rec(b).bottom),
         overflow:Math.max(0,Math.round(rec(f).bottom-bottom)),right:Math.max(...[...s.querySelectorAll('img,table,.body,.refs')].map(x=>Math.ceil(rec(x).right-rec(s).right))),
         images:s.querySelectorAll('img').length,bodySize:st.fontSize}
     })
   })
   const bad=checks.filter(c=>c.overflow>1||c.right>0)
   const docinfo={html:hash(doc),browser:browser.version(),errors,requests,sizes,checks,overflow:bad.map(x=>x.number)}
   console.log(sizes.map(s=>[s.width,s.overflow,s.nav_horizontal,s.tableScrollers]),'overflow',bad.map(x=>[x.number,x.overflow]),'spare',checks.map(h=>h.spare))
   if(!preview){
      assert.deepEqual(bad,[]);assert.deepEqual(errors,[]);assert.deepEqual(requests,[])
      assert.ok(sizes.every(s=>s.sheets===20&&s.figures===7&&s.internalLinks===0&&s.overflow===0&&s.nav_horizontal===0))
   }
   await page.pdf({path:out,preferCSSPageSize:true,printBackground:true,tagged:true,outline:true,displayHeaderFooter:false})
   docinfo.pdf=hash(out)
   fs.writeFileSync(log,JSON.stringify(docinfo,null,2)+'\n')
   console.log('Print edition',docinfo.pdf)
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
