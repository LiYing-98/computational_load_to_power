// Render the local notebook export in an isolated, headless Edge context.
const { chromium } = require('playwright');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

async function main() {
  const root = path.resolve(__dirname, '..');
  const names = { A: 'task_A_coverage', B: 'task_B_variable_load' };
  const stage = process.argv[2];
  if (!Object.hasOwn(names, stage)) throw new Error('Choose A or B.');
  const out = path.join(root, 'reproducibility', 'visual_review');
  await fs.mkdir(out, { recursive: true });
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
    args: ['--disable-background-networking', '--disable-crash-reporter']
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1250, height: 840 } });
    await page.route(/^https?:/, route => route.abort());
    await page.goto(pathToFileURL(path.join(root, 'notebooks', names[stage] + '.html')).href,
      { waitUntil: 'domcontentloaded' });
    await page.screenshot({path: path.join(out, 'task_' + stage + '_html_opening.png')});
    const imgs = page.locator('img[src^="data:image/png"]');
    const count = await imgs.count();
    console.log('Embedded figures:', count);
    if (count) {
      await imgs.nth(Math.min(1, count - 1)).scrollIntoViewIfNeeded();
      await page.screenshot({path: path.join(out, 'task_' + stage + '_html_example.png')});
    }
    console.log(await page.locator('h1,h2').allTextContents());
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
