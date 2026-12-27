/* No network, no user profile. Test our generated static local report only. */
const {chromium}=require('playwright');
const {resolve,join}=require('path'),{pathToFileURL}=require('url');
const assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
  const base=resolve(__dirname,'..'), tmp=join(base,'.runtime','view');
  fs.mkdirSync(tmp,{recursive:true});
  const edge=process.env.STEP5_CHROMIUM||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
  const browser=await chromium.launch({executablePath:edge,headless:true,chromiumSandbox:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  try{
    const ctx=await browser.newContext({offline:true,serviceWorkers:'block',locale:'zh-CN',viewport:{width:1440,height:1020}});
    const page=await ctx.newPage(),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,200));});
    await page.goto(pathToFileURL(join(base,'reports','review.html')).href);
    await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(img=>{img.loading='eager';return img.decode()}))});
    const check=async()=>page.evaluate(()=>({inner:window.innerWidth,width:document.documentElement.scrollWidth,
        brokenImgs:[...document.images].filter(x=>!x.naturalWidth).length,figures:document.querySelectorAll('.tile').length,
        targets:[...document.querySelectorAll('a[href^="#"]')].filter(x=>!document.querySelector(x.hash)).length,
        bodyRows:document.querySelectorAll('#compare tbody tr').length,headings:document.querySelectorAll('h1').length,
        blocks:document.querySelectorAll('section').length,unparsed:document.querySelectorAll('p').length && document.body.innerText.includes('|---')}));
    const desktop=await check();assert.equal(desktop.width,desktop.inner);
    assert.equal(desktop.brokenImgs,0);assert.equal(desktop.targets,0);assert.equal(desktop.bodyRows,5);
    assert.equal(desktop.figures,23);assert.equal(desktop.blocks,9);assert.equal(desktop.unparsed,false);
    await page.screenshot({path:join(tmp,'intro.png')});
    await page.locator('nav a[href="#lookup"]').click();
    await page.screenshot({path:join(tmp,'lookup.png')});
    const result=await page.evaluate(()=>{
      const qs=x=>document.querySelector(x), data=JSON.parse(qs('#data').textContent);
      let folds=0,models=0,direct=0,unknown=0,fallback=0,errors=[];
      for(const s of qs('#scheme').options){
        qs('#scheme').value=s.value;
        for(const j of qs('#job').options){
          qs('#job').value=j.value;qs('#job').dispatchEvent(new Event('change'));
          const r=data[s.value].find(x=>x[0]===j.value);
          folds++;
          if(!qs('#meta').innerText.includes(r[3])||!qs('#atlas').href.endsWith('/'+r[6]+'.png'))errors.push([s.value,j.value,'meta']);
          let i=0;
          for(const y of qs('#rows').rows){
            const a=r[8+i++];models++;
            if(y.className!==a[1])errors.push([s.value,j.value,'branch']);
            if(a[1]==='unknown'){
              unknown++;
              if(y.cells[1].textContent!=='未知'||y.cells[4].textContent!=='—'||a[5]!==null)errors.push([s.value,j.value,'unknown']);
            }else{
              if(a[1]==='direct')direct++;else fallback++;
              if(a[5]===null||Math.abs(Number(y.cells[4].textContent)-a[5])>.000501)errors.push([s.value,j.value,'MAE']);
            }
          }
        }
      }
      return {folds,models,direct,fallback,unknown,errors};
    });
    assert.deepEqual(result.errors,[]);assert.equal(result.folds,368);assert.equal(result.models,1840);
    await page.selectOption('#scheme','prior');await page.selectOption('#job','N10742981');
    assert((await page.locator('#hint').innerText()).includes('8.052'));
    await page.setViewportSize({width:390,height:844});
    await page.evaluate(()=>document.querySelector('#lookup').scrollIntoView());
    const mobile=await check();assert.equal(mobile.width,mobile.inner);
    await page.screenshot({path:join(tmp,'mobile.png')});
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({status:'PASS',runtime:process.version,playwright:require('playwright/package.json').version,chromium:browser.version(),desktop,mobile,result,errors}));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
