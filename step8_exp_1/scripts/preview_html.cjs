// Render the local notebook exports with an isolated, offline browser.
const path = require("node:path");
const fs = require("node:fs/promises");
const { pathToFileURL } = require("node:url");
const { createRequire } = require("node:module");
const { createHash } = require("node:crypto");
const root = path.resolve(__dirname, "..");
const runtime = path.join(root, ".runtime", "html-render");
const target = path.join(root, "reproducibility", "html_previews");
const load = createRequire(path.join(root,"..","step8",".runtime","loader.cjs"));
const { chromium } = load("playwright");

(async () => {
  await fs.mkdir(runtime, { recursive:true });
  await fs.mkdir(target, { recursive:true });
  const context = await chromium.launchPersistentContext(path.join(runtime,"profile"), {
    executablePath:process.env.EXP_EDGE || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    headless:true, viewport:{ width:1230, height:830 },
    args:["--disable-sync","--disable-extensions","--disable-background-networking","--no-first-run"],
    env:{ ...process.env, TEMP:runtime,TMP:runtime }
  });
  const receipts = [];
  try {
    await context.route(/^https?:/, route => route.abort());
    const page = await context.newPage();
    for (const [section,name] of [["A","task_A_coverage"],["B","task_B_variable_load"]]) {
      const file = path.join(root,"notebooks",name+".html");
      await page.goto(pathToFileURL(file).href,{waitUntil:"domcontentloaded"});
      await page.locator("img").evaluateAll(async images => {await Promise.all(images.map(i=>i.decode()));});
      await page.screenshot({path:path.join(target,section+"_opening.png")});
      const charts = page.locator("img");
      for (let i=0;i<await charts.count();i++) {
        await charts.nth(i).screenshot({path:path.join(target,section+"_figure_"+(i+1)+".png")});
      }
      if (section==="B") {
        await page.locator("h3").filter({hasText:"两次实际调用"}).evaluate(el=>el.scrollIntoView());
        await page.screenshot({path:path.join(target,"B_API_examples.png")});
      }
      receipts.push({notebook:name,html_sha256:createHash("sha256").update(await fs.readFile(file)).digest("hex"),
         heading:await page.locator("h1").first().innerText(),
         decoded_figures:await charts.count(),tables:await page.locator("table").count()});
    }
    await fs.writeFile(path.join(target,"browser_check.json"),JSON.stringify(receipts,null,2));
    console.log(JSON.stringify(receipts));
  } finally { await context.close(); }
})().catch(err=>{console.error(err);process.exitCode=1;});

