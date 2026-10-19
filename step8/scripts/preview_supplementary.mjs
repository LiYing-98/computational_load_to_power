// Offline visual inspection helper. Does not modify scientific outputs.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath,pathToFileURL} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const require=createRequire(path.join(root,'.runtime','loader.cjs'));
const {chromium}=require('playwright');
const html=path.join(root,'11_supplementary/notebooks/supplementary_walkthrough.html');
const output=path.join(root,'11_supplementary/notebooks/previews');
const temporary=path.join(root,'.runtime/supp_browser_tmp');
const hash=async p=>createHash('sha256').update(await fs.readFile(p)).digest('hex');
const before=await hash(html);
await fs.mkdir(output,{recursive:true});await fs.mkdir(temporary,{recursive:true});
const browser=await chromium.launchPersistentContext(path.join(root,'.runtime/supp_browser'),{
  executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  headless:true,viewport:{width:1600,height:1100},
  args:['--disable-background-networking','--no-first-run','--no-default-browser-check','--disable-sync','--disable-extensions'],
  env:{...process.env,TEMP:temporary,TMP:temporary},
});
try {
  await browser.route('**/*',route=>/^https?:/.test(route.request().url())?route.abort():route.continue());
  const page=await browser.newPage();
  await page.goto(pathToFileURL(html).href,{waitUntil:'domcontentloaded'});
  const screenshots={};
  for(const [heading,name] of [[null,'top'],['Source and frozen protocol','source'],
    ['Sensitivity comparisons','sensitivity'],['Generalization stress','stress'],
    ['Predeclared N/A and failures','inapplicable'],['Acceptance and limitations','acceptance']]) {
    if(heading) await page.getByRole('heading',{name:heading,exact:true}).first().scrollIntoViewIfNeeded();
    const file=path.join(output,name+'.png');
    await page.screenshot({path:file});screenshots[name+'.png']=await hash(file);
  }
  // Also preserve the full rendered document for checking rows below each viewport.
  const full=path.join(output,'full.png');await page.screenshot({path:full,fullPage:true});
  screenshots['full.png']=await hash(full);
  await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));
  const bottom=path.join(output,'bottom.png');await page.screenshot({path:bottom});
  screenshots['bottom.png']=await hash(bottom);
  if(await hash(html)!==before)throw Error('HTML changed during read-only preview');
  const result={status:'ACTUAL_INSPECTION_PENDING',html_sha256:before,
    remote_requests_blocked:true,html_unchanged:true,screenshots};
  await fs.writeFile(path.join(output,'browser_receipt.json'),JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result));
} finally {await browser.close();}
