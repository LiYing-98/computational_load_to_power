// Offline, read-only HTML visual QA in an isolated Edge profile. No user session.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath,pathToFileURL} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const require=createRequire(path.join(root,'.runtime','loader.cjs'));
const {chromium}=require('playwright');
const html=path.join(root,'notebooks','paper_pipeline_walkthrough.html');
const hash=async p=>createHash('sha256').update(await fs.readFile(p)).digest('hex');
const before=await hash(html);
const output=path.join(root,'reports','notebook_previews');
const temporary=path.join(root,'.runtime','browser_tmp');
await fs.mkdir(output,{recursive:true});await fs.mkdir(temporary,{recursive:true});
const browser=await chromium.launchPersistentContext(path.join(root,'.runtime','notebook_browser'),{
  executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  headless:true,viewport:{width:1600,height:1100},
  args:['--disable-background-networking','--no-first-run','--no-default-browser-check','--disable-sync','--disable-extensions'],
  env:{...process.env,TEMP:temporary,TMP:temporary},
});
try {
  await browser.route('**/*',route=>/^https?:/.test(route.request().url())?route.abort():route.continue());
  const page=await browser.newPage();
  await page.goto(pathToFileURL(html).href,{waitUntil:'domcontentloaded'});
  await page.locator('img').evaluateAll(async images=>{await Promise.all(images.map(i=>i.decode()));});
  await page.screenshot({path:path.join(output,'notebook_top.png')});
  for (const [heading,name] of [['9. Fixed Confirmatory predictions','notebook_confirmatory'],
                                ['10. Matched-support analysis','notebook_matched'],
                                ['Support and information burden','notebook_engineering_support'],
                                ['Independent level-candidate metrics','notebook_engineering_metrics'],
                                ['Development adjacent locked-comparator evidence','notebook_engineering_dev_pair'],
                                ['Confirmatory adjacent locked-comparator evidence','notebook_engineering_conf_pair'],
                                ['Acceptance status and limitations','notebook_acceptance']]) {
    await page.getByRole('heading',{name:heading,exact:true}).scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,name+'.png')});
  }
  await page.locator('img').nth(6).screenshot({path:path.join(output,'notebook_figure7.png')});
  const bad=await page.locator('img').evaluateAll(images=>images.filter(i=>!i.complete||i.naturalWidth===0).length);
  if(bad)throw Error('Undecoded Notebook figure');
  if(await hash(html)!==before)throw Error('HTML changed during read-only preview');
  const result={status:'SCREENSHOTS_READY_ACTUAL_INSPECTION_PENDING',html_sha256:before,
    image_count:await page.locator('img').count(),remote_requests_blocked:true,html_unchanged:true};
  await fs.writeFile(path.join(output,'browser_receipt.json'),JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result));
} finally {await browser.close();}
