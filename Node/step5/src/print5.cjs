// Local HTML to PDF. No network or profile access.
const path=require('path'),fs=require('fs'),{pathToFileURL}=require('url');
let pw;try{pw=require('playwright')}catch(e){pw=require(path.resolve(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'))}
const R=path.resolve(__dirname,'..');
async function main(){
 const edge=process.env.NODE5_BROWSER||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
 const browser=await pw.chromium.launch({headless:true,executablePath:fs.existsSync(edge)?edge:undefined,args:['--disable-sync','--no-first-run','--disable-background-networking','--disable-component-update']});
 try{
 const cx=await browser.newContext({locale:'zh-CN',offline:true});await cx.route('**/*',r=>r.request().url().startsWith('file:')?r.continue():r.abort());
 const p=await cx.newPage();await p.emulateMedia({media:'print'});
 let receipt={browser:browser.version(),node:process.version};
 for (const name of ['decision','report','revision/report']){
  await p.goto(pathToFileURL(path.join(R,name+'.html')).href);
  await p.addStyleTag({content:'@page{size:A4;margin:0}body{margin:0;color:#172f45}section{box-sizing:border-box;width:210mm;height:296.5mm;position:relative;break-after:page;padding:20mm 16mm 18mm}section:last-child{break-after:auto}aside,footer{position:absolute;left:16mm;right:16mm;font-size:9pt;color:#537082;display:flex;justify-content:space-between}aside{top:9mm;letter-spacing:.1em;border-bottom:1pt solid #16847d;padding-bottom:1mm}footer{bottom:8mm;padding-top:1.6mm;border-top:.65pt solid #c5d4db}main{display:flow-root;line-height:1.62}main>:first-child{margin-top:0}main>:last-child{margin-bottom:0}p{margin:.68em 0}h1{font-size:1.83em;margin:0 0 .5em}h2{font-size:1.48em;border:none;color:#12516a;margin:.9em 0 .32em;padding:0}h3{font-size:1.16em;margin:.78em 0 .35em;color:#185772}table{font-size:.89em;line-height:1.4}td,th{padding:.48em .44em}ul{padding-left:1.4em}li{margin-bottom:.46em}img{height:auto;object-fit:contain;max-height:none}hr{display:none}'});
  const layout=await p.evaluate(async name=>{
   await document.fonts.ready;
   const children=Array.from(document.body.children).filter(x=>x.tagName!='HEADER');
   const points=Array.from({length:children.length+1},(_,i)=>i);
   if(!children.length||children.some(x=>x.tagName!='ARTICLE'||!x.textContent.trim()))throw Error('invalid sections');
   if([...document.images].some(i=>!i.naturalWidth))throw Error('image missing');
   document.querySelectorAll('a').forEach(x=>{if(x.href.startsWith('file:'))x.removeAttribute('href')});
   document.body.replaceChildren();
   return points.slice(0,-1).map((begin,i)=>{
    const s=document.createElement('section');document.body.append(s);
    s.innerHTML='<aside><b>NODE 05　 /　 非 GPU 合计与剩余项</b><span>'+(name=='decision'?'决策摘要':name.startsWith('revision')?'专项复算':'研究报告')+'　　 5.1　2026.12.21</span></aside><main></main><footer><span>算电协同　 ·　 服务器功率建模研究　　/　　提交审查</span><span>'+(i+1)+'　 /　 '+(points.length-1)+'</span></footer>';
    const m=s.querySelector('main');m.append(...children[begin].children);
    if(m.querySelector('img'))m.querySelector('img').style.maxHeight='102mm';
    let size=11.75,gap;
    for(;size>=8.75;size-=.125){
     m.style.fontSize=size+'pt';gap=s.querySelector('footer').getBoundingClientRect().top-m.getBoundingClientRect().bottom;
     if(gap>=15&&m.scrollWidth<=m.clientWidth+1)break;
    }
    return [begin,size,Math.floor(gap),m.scrollWidth-m.clientWidth];
   })
  },name);
  console.log(name,JSON.stringify(layout));receipt[name]=layout;
  if(layout.some(z=>z[1]<8.75||z[2]<14||z[3]>1))throw Error('layout overflow');
  await p.pdf({path:path.join(R,name+'.pdf'),format:'A4',printBackground:true,preferCSSPageSize:true,outline:true,tagged:true});
 }
 fs.writeFileSync(path.join(R,'reproducibility/render.json'),JSON.stringify(receipt,null,2));
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
