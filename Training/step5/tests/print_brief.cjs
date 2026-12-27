/* Local rendering of static A4 sheets only. */
const {chromium}=require('playwright');
const {resolve,join}=require('path'),{pathToFileURL}=require('url');
const assert=require('node:assert/strict');
(async()=>{
  const base=resolve(__dirname,'..'), tmp=join(base,'.runtime','view');
  const edge=process.env.STEP5_CHROMIUM||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
  const browser=await chromium.launch({executablePath:edge,headless:true,chromiumSandbox:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  try{
    const ctx=await browser.newContext({offline:true,serviceWorkers:'block',locale:'zh-CN',viewport:{width:800,height:1123}});
    const page=await ctx.newPage(),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(pathToFileURL(join(tmp,'brief.html')).href);
    await page.emulateMedia({media:'print'});
    await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(img=>img.decode()))});
    const sheets=await page.evaluate(()=>[...document.querySelectorAll('article')].map(a=>({
      title:a.querySelector('h1').innerText,
      clearance_px:Math.round(a.querySelector('footer').getBoundingClientRect().top-a.querySelector('main').getBoundingClientRect().bottom),
      wide:a.scrollWidth-a.clientWidth,
      imgErrors:[...a.querySelectorAll('img')].filter(x=>!x.naturalWidth).length
    })));
    console.log(JSON.stringify(sheets));assert.equal(sheets.length,6);
    assert(sheets.every(s=>s.clearance_px>=7&&s.wide<=1&&s.imgErrors===0));assert.deepEqual(errors,[]);
    await page.pdf({path:join(tmp,'brief.pdf'),printBackground:true,preferCSSPageSize:true,tagged:true,outline:true});
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
