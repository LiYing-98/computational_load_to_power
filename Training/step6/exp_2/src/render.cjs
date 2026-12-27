// Render the local report in a fresh offline browser context. Target must not exist.
const fs = require('node:fs'), path = require('node:path'), {pathToFileURL}=require('node:url');
const { chromium } = require('playwright');
const root=path.resolve(__dirname,'..');
const src=path.join(root,'reports','main.md');
const css=String.raw`
@page {size:A4;margin:0}
*{box-sizing:border-box}
body {font:11pt/1.62 'Microsoft YaHei','Noto Sans CJK SC',sans-serif;color:#19334a;margin:0;font-weight:400;background:white;
 -webkit-print-color-adjust:exact;print-color-adjust:exact;font-variant-numeric:tabular-nums}
section {position:relative;width:210mm;height:296.75mm;break-after:page;padding:20mm 15mm 15mm}
section:last-child {break-after:auto}
header,footer {left:15mm;right:15mm;position:absolute;display:flex;align-items:center;justify-content:space-between;
 font-size:8.5pt;font-weight:500;line-height:1.35;color:#465e71;letter-spacing:.05em}
header {top:8mm;padding:0 0 2.3mm;border-bottom:.4mm solid #d3e1e8}
header span {display:inline-flex;align-items:center;color:#00716f;font-weight:700}
header span:before {display:inline-block;content:'';width:2.4mm;height:2.4mm;background:#00847e;margin:0 2.6mm 0 0}
footer {bottom:6.5mm;border-top:.25mm solid #d3e1e8;padding:1.7mm 0 0;font-size:8.2pt}
footer b {color:#163d57;font-size:9pt;letter-spacing:0}
.holder {height:100%;width:100%;position:relative}
article {display:flow-root;--base:14.7px;--pic:375px;--step:1;font-size:var(--base);line-height:1.6}
h1,h2,h3 {break-after:avoid}
h1,h2 {line-height:1.37;letter-spacing:.01em;color:#112f48;font-weight:700;margin:0 0 .52em}
h1 {font-size:2.1em;margin:0 0 .22em}
h2 {font-size:1.61em}
h2 span {color:#007b77;font-weight:600;padding-right:2.8mm;margin-right:2.5mm;border-right:1px solid #9dcbc6}
h3 {font-size:1.11em;line-height:1.41;color:#006c68;font-weight:700;margin:calc(.93em * var(--step)) 0 .32em}
h2+h3 {margin-top:0}
p {margin:0 0 calc(.68em * var(--step));text-align:justify;text-justify:inter-ideograph;overflow-wrap:break-word}
strong {font-weight:700;color:#0a344d}
a,.relative {color:#006b70;text-decoration:none}
a {border-bottom:1px solid #78baba}
blockquote {page-break-inside:avoid;margin:.74em 0 .82em;background:#eaf5f3;border-left:.95mm solid #007d78;
 padding:.72em .9em;line-height:1.58}
blockquote p {margin:0;color:#11374b}
blockquote strong {color:#006861}
.first h1+p {font-size:.87em;color:#597082;margin-bottom:1.25em}
.first h1+p strong{color:#466172;letter-spacing:.07em;font-weight:500}
.first blockquote {padding:.94em 1em;font-size:1.08em;margin:0 0 1em}
ul,ol {margin:.42em 0 calc(.75em * var(--step));padding-left:1.5em}
li {margin:.28em 0;text-align:justify}
li::marker{font-weight:700;color:#007b77}
table {margin:calc(.66em * var(--step)) 0 calc(.92em * var(--step));border-collapse:collapse;font-size:.906em;line-height:1.48;
 width:100%;text-align:left;border-bottom:1px solid #c9d8e0}
thead{background:#193950;color:white}
th,td {padding:calc(.425em * var(--step)) .60em;vertical-align:top;overflow-wrap:break-word;line-break:auto}
th {font-weight:600;text-align:left}
th a,th .relative {color:white}
td {border-bottom:1px solid #d7e3eb}
tbody tr:nth-child(even){background:#eff5f8}
td:first-child{font-weight:600;color:#163c55}
table.wide {font-size:.879em}
.wide td,.wide th {padding-left:.48em;padding-right:.48em}
.wide td:first-child,.wide th:first-child {white-space:nowrap}
.small td:first-child,.small th:first-child {min-width:14%;max-width:25%}
:is(section:nth-child(4),section:nth-child(5),section:nth-child(11),section:nth-child(20),section:nth-child(25),section:nth-child(28),section:nth-child(29)) .small :is(th,td):first-child{white-space:nowrap}
section:nth-child(4) .small th:first-child,section:nth-child(5) .small th:first-child {width:17%}
section:nth-child(18) .small th {white-space:nowrap}
section:nth-child(18) .small td:first-child{white-space:nowrap}
section:nth-child(18) .small th:first-child{width:38%}
section:nth-child(24) .small th:nth-child(2){width:16%}
section:nth-child(28) .small th:first-child {width:16%}
section:nth-child(29) .small th:first-child {width:24%}
section:nth-child(20) .small th:nth-child(3){width:16%}
.photo {display:flex;justify-content:center;margin:.15em auto calc(.9em * var(--step));border:1px solid #dbe6ed;background:#fff;line-height:0}
img {display:block;height:auto;width:auto;max-width:100%;max-height:var(--pic)}
article>:last-child{margin-bottom:0}
`;
function category(i){
  if(i===0)return '规划判断';
  if(i<5)return '研究设计与计量';
  if(i<11)return '观测与证据审查';
  if(i<15)return '设备与供电路径';
  if(i<19)return '限额与部署台数';
  if(i<24)return '模型与条件比较';
  if(i<28)return '规划程序与案例';
  return '验收与科研建议';
}
async function main(){
 const dest=process.argv[2]&&path.resolve(process.argv[2]);
 if(!dest||fs.existsSync(dest)||path.extname(dest).toLowerCase()!=='.pdf')throw Error('Specify a new external PDF');
 const {marked}=await import(pathToFileURL(require.resolve('marked')).href);
 const parts=fs.readFileSync(src,'utf8').trim().split(/\n(?=## )/);
 if(parts.length!==30)throw Error('unexpected chapter count');
 const pages=parts.map((part,i)=>{
  let md=marked.parse(part,{gfm:true});
  md=md.replace(/<h2>(\d\d)　/g,'<h2><span>$1</span>');
  md=md.replace(/<a href="([^"]*)">([\s\S]*?)<\/a>/g,(m,url,title)=>{
   if(/^https:\/\//.test(url))return m;
   return '<span class="relative">'+title+'</span>';
  });
  md=md.replace(/<p><img src="(\.\.\/figures\/F\d\d_\w+\.png)" alt="([^"]*)"><\/p>/g,(_,link,alt)=>{
    let data=fs.readFileSync(path.resolve(path.dirname(src),link)).toString('base64');
    return '<div class="photo"><img src="data:image/png;base64,'+data+'" alt="'+alt+'"></div>';
  });
  if(/<img src="(?!data:)/.test(md))throw Error('unexpected media source');
  return '<section class="'+(i?'normal':'first')+'"><header><span>算电协同　/　课题一</span><div>训练业务研究　·　'+category(i)+'</div></header><div class="holder"><article>'+md+
  '</article></div><footer><span>TRAINING　/　STEP 6　/　EXP 2　　　科研审查稿</span><b>'+String(i+1).padStart(2,'0')+'　/　'+parts.length+'</b></footer></section>';
 });
 const browser=await chromium.launch({executablePath:process.env.EDGE_PDF_EXE||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
   headless:true,args:['--disable-background-networking','--disable-component-update','--no-first-run','--disable-sync']});
 try{
  const page=await browser.newPage({offline:true});
  await page.emulateMedia({media:'print'});
  await page.setContent('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>训练服务器剩余功率与部署容量 · Training Step6 Exp2</title><style>'+css+'</style></head><body>'+pages.join('')+'</body></html>',{waitUntil:'load'});
  const layout=await page.evaluate(async()=>{
   await document.fonts.ready;await Promise.all(Array.from(document.images,x=>x.decode()));
   const out=[];
   for(const a of document.querySelectorAll('article')){
    const box=a.parentElement, i=out.length+1;
    for(const t of a.querySelectorAll('table'))t.classList.add(t.rows[0].cells.length>=5?'wide':'small');
    function trial(p,step,pic){
     a.style.setProperty('--base',p+'px');a.style.setProperty('--step',step);a.style.setProperty('--pic',pic+'px');
     return a.getBoundingClientRect().height<=box.getBoundingClientRect().height-4 && a.scrollWidth<=box.clientWidth+1;
    }
    let good=false;
    for(const [pct,s,img]of [[16,1.12,450],[15.6,1.08,438],[15.2,1.04,425],[15,1,412],[14.8,1,380],[14.6,1,359],[14.5,.96,346],
     [14.4,.92,335],[14.25,.92,318],[14.1,.89,305],[14,.86,290],[13.9,.84,280],[13.7,.82,270],[13.5,.81,265],[13.3,.80,260],[13,.76,250],[12.8,.75,246],[12.5,.73,240],[12,.7,238]]){
      if(trial(pct,s,img)){good=true;break;}
    }
    const img=a.querySelector('img');
    out.push({page:i,good,font_px:parseFloat(getComputedStyle(a).fontSize),fill:Math.round(100*a.getBoundingClientRect().height/box.getBoundingClientRect().height),
        image_px:img&&img.width,overhang:a.scrollWidth-box.clientWidth});
   }
   return {pages:out,images:document.images.length,tables:document.querySelectorAll('table').length,links:document.links.length};
  });
  console.log(JSON.stringify(layout));
  if(layout.pages.some(x=>!x.good)||layout.images!==12)throw Error('layout did not fit');
  const data=await page.pdf({format:'A4',preferCSSPageSize:true,printBackground:true,outline:true,tagged:true,displayHeaderFooter:false});
  fs.writeFileSync(dest,data,{flag:'wx'});
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
