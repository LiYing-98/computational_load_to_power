// Local HTML to PDF. No network or profile access.
const path=require('path'),fs=require('fs'),{pathToFileURL}=require('url');
let pw;try{pw=require('playwright')}catch(e){pw=require(path.resolve(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'))}
const R=path.resolve(__dirname,'..');
async function main(){
 const edge=process.env.NODE4_BROWSER||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
 const browser=await pw.chromium.launch({headless:true,executablePath:fs.existsSync(edge)?edge:undefined,args:['--disable-sync','--no-first-run','--disable-background-networking','--disable-component-update']});
 try{
 const cx=await browser.newContext({locale:'zh-CN',offline:true});await cx.route('**/*',r=>r.request().url().startsWith('file:')?r.continue():r.abort());
 const p=await cx.newPage();await p.emulateMedia({media:'print'});
 let receipt={browser:browser.version(),node:process.version};
 for (const name of ['decision','report','revision/report']){
  await p.goto(pathToFileURL(path.join(R,name+'.html')).href);
  await p.addStyleTag({content:'@page{size:A4;margin:0}body{margin:0;color:#172f45}section{box-sizing:border-box;width:210mm;height:296.5mm;position:relative;break-after:page;padding:20mm 16mm 18mm}section:last-child{break-after:auto}aside,footer{position:absolute;left:16mm;right:16mm;font-size:9pt;color:#537082;display:flex;justify-content:space-between}aside{top:9mm;letter-spacing:.1em;border-bottom:1pt solid #16847d;padding-bottom:1mm}footer{bottom:8mm;padding-top:1.6mm;border-top:.65pt solid #c5d4db}main{display:flow-root;line-height:1.56}main>:first-child{margin-top:0}main>:last-child{margin-bottom:0}p{margin:.68em 0}h1{font-size:1.83em;margin:0 0 .5em}h2{font-size:1.27em;border:none;color:#12516a;margin:.9em 0 .32em;padding:0}h3{font-size:1.16em;margin:.78em 0 .35em;color:#185772}table{font-size:.89em;line-height:1.4}td,th{padding:.48em .44em}ul{padding-left:1.4em}li{margin-bottom:.46em}img{height:auto;max-height:none}hr{display:none}'});
  const layout=await p.evaluate(async name=>{
   await document.fonts.ready;
   const children=Array.from(document.body.children).filter(x=>x.tagName!='HEADER');
   const points=name=='decision'?[0,12,24]:name=='revision/report'?[0,12,20,25,30,35]:[0,10,16,21,27,33,41,48,55,62,68,74,77,85,93];
   if(children.length!=points.at(-1))throw Error(children.length+' blocks');
   if([...document.images].some(i=>!i.naturalWidth))throw Error('image missing');
   document.querySelectorAll('a').forEach(x=>{if(x.href.startsWith('file:'))x.removeAttribute('href')});
   document.body.replaceChildren();
   return points.slice(0,-1).map((begin,i)=>{
    const s=document.createElement('section');document.body.append(s);
    s.innerHTML='<aside><b>NODE 04　 /　 CPU 封装功率</b><span>'+(name=='decision'?'决策摘要':name=='revision/report'?'专项修订':'研究报告')+'　　 2026.12.20</span></aside><main></main><footer><span>算电协同　 ·　 服务器功率建模研究　　/　　提交审查</span><span>'+(i+1)+'　 /　 '+(points.length-1)+'</span></footer>';
    const m=s.querySelector('main');const titles={10:'1.1　预登记需求与线索分布',16:'1.2　重点线索回查',33:'3.1　运行与后置短窗的比较',85:'6.2　规模偏差的适用条件'};
    if(name=='report'&&titles[begin])m.innerHTML='<h3>'+titles[begin]+'</h3>';
    children.slice(begin,points[i+1]).forEach(x=>m.append(x));
    let size=11.25,gap;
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
