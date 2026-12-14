// Human review copies of frozen research results. No model calculations in Excel.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const [file, root] = process.argv.slice(2);
const runtime = createRequire(path.resolve(root,'node','package.json'));
const {Workbook, SpreadsheetFile} = await import(pathToFileURL(runtime.resolve('@oai/artifact-tool')));
const plan = JSON.parse(await fs.readFile(file,'utf8'));
const wb = Workbook.create();
const ink = '#203C52';
const font = {name:'Helvetica Neue',size:10,color:ink};
function col(n) {
  let s = '';
  for(;n;n=Math.floor((n-1)/26)) s = String.fromCharCode(65+(n-1)%26)+s;
  return s;
}
function width(s) {
  return typeof s === 'string' ? [...s].reduce((n,c)=>n+(c.codePointAt(0)>255?2:1),0) : 0;
}
for (const [i,t] of plan.sheets.entries()) {
  const sheet = wb.worksheets.add(t.name);
  if(i===0) sheet.tabColor='#096E6A';
  sheet.showGridLines = false;
  const rows=t.rows.length, cols=t.header.length;
  const last=col(cols+1);
  const title=sheet.getRange('B2:'+last+'2');
  title.format.font = {...font,bold:true,size:14};
  title.format.borders = {bottom:{style:'thin',color:'#74A9B4'}};
  title.format.rowHeight=24;
  sheet.getRange('B2').values=[[t.title+'    (proxy_only)']];
  sheet.getRange('B3').values=[[t.name]];
  sheet.getRange('B3').format.font={...font,bold:true,color:'#166970'};
  sheet.getRange('C3').values=[[t.note]];
  sheet.getRange('C3').format.font={...font,italic:true,color:'#41586A'};
  sheet.getRange('B3').format.rowHeight=18;
  sheet.getRange('A1').format.columnWidth=2.83203125;
  const head=sheet.getRangeByIndexes(4,1,1,cols);
  const body=sheet.getRangeByIndexes(5,1,rows,cols);
  head.values=[t.header];
  body.values=t.rows;
  body.format.font=font;
  body.format.rowHeight=14;
  body.format.verticalAlignment='center';
  const lineCounts=new Array(rows).fill(1);
  for(let j=0;j<cols;j++){
    const field=t.header[j], range=sheet.getRangeByIndexes(5,j+1,rows,1);
    const widths=t.rows.map(r=>width(r[j]));
    const longest=Math.max(...widths);
    const size=Math.max(j===0?20:14.5,width(field)*1.18+6,Math.min(rows<250?78:106,longest*1.13+4));
    range.format.columnWidth=size;
    if(t.formats[j]){
      range.setNumberFormat(t.formats[j]);
      range.format.horizontalAlignment='right';
    } else {
      range.format.horizontalAlignment='left';
      if(longest>size-3){
        range.format.wrapText=true;
        widths.forEach((w,k)=>lineCounts[k]=Math.max(lineCounts[k],Math.ceil(w/(size*.84))));
      }
    }
  }
  for(let k=0;k<rows;k++){
    if(lineCounts[k]>1) sheet.getRangeByIndexes(k+5,1,1,cols).format.rowHeight=Math.min(398,16*lineCounts[k]);
  }
  const table=sheet.tables.add('B5:'+last+(rows+5),true,'Kestrel'+(i+1));
  table.style='TableStyleLight1';
  table.showFilterButton=true;
  head.format.fill=i?'#263F55':'#0D6668';
  head.format.font={...font,color:'#FFFFFF',bold:true};
  head.format.horizontalAlignment='center';
  head.format.verticalAlignment='center';
  head.format.rowHeight=14;
  head.format.borders={insideVertical:{style:'thin',color:'#FFFFFF'}};
  sheet.freezePanes.freezeRows(5);
  sheet.freezePanes.freezeColumns(2);
  console.log('prepared', t.name, rows, cols);
}
wb.recalculate();
const inspect=await wb.inspect({kind:'table',range:plan.sheets[0].name+'!B5:G9',include:'values,formulas',tableMaxRows:5,tableMaxCols:6,maxChars:500});
console.log(inspect.ndjson);
const err=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:10}});
if(/#(REF!|DIV\/0!|VALUE!|NAME\?|N\/A|NUM!|NULL!|SPILL!|CALC!)/.test(err.ndjson)) throw Error(err.ndjson);
for(const [i,t] of plan.sheets.entries()){
  const range='A1:'+col(Math.min(t.header.length+1, i?7:9))+Math.min(t.rows.length+5, i?9:12);
  const blob=await wb.render({sheetName:t.name,range,scale:1,format:'png'});
  await fs.writeFile(path.join(plan.preview,String(i+1).padStart(2,'0')+'.png'),new Uint8Array(await blob.arrayBuffer()));
}
await (await SpreadsheetFile.exportXlsx(wb)).save(plan.output);
console.log('saved',plan.output);
process.exit(0);
