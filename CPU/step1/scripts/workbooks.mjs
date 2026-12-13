// Read-only Excel views. All statistical work is upstream in Parquet / CSV.
import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const [runtime, planPath] = process.argv.slice(2);
const requireRuntime = createRequire(path.resolve(runtime, 'node', 'package.json'));
const {Workbook, SpreadsheetFile} = await import(pathToFileURL(requireRuntime.resolve('@oai/artifact-tool')));
const plan = JSON.parse(await fs.readFile(planPath,'utf8'));
const book = Workbook.create();
const ink = '#233B50';
const font = {name:'Helvetica Neue',size:10,color:ink};
function col(index) {
  let out = '';
  while (index) {
    out = String.fromCharCode(65 + (index-1)%26) + out;
    index = Math.floor((index-1)/26);
  }
  return out;
}
function width(text) {
  return [...String(text)].reduce((n,c)=>n+(c.codePointAt(0)>255?2:1),0);
}
for (const [i,s] of plan.sheets.entries()) {
  const ws = book.worksheets.add(s.name);
  ws.showGridLines = false;
  const rows = s.rows.length;
  const cols = s.header.length;
  const last = col(cols+1);
  const body = ws.getRangeByIndexes(5,1,rows,cols);
  const top = ws.getRange('B2:'+last+'2');
  top.format.font = {...font,bold:true,size:14};
  top.format.borders = {bottom:{style:'thin',color:'#79A2B6'}};
  top.format.rowHeight = 24;
  ws.getRange('B2').values=[[s.title+'    |    proxy_only']];
  ws.getRange('B3').values=[[s.name]];
  ws.getRange('B3').format.font={...font,bold:true,color:'#336B87'};
  ws.getRange('C3').values=[[s.note+'    /    '+s.source]];
  ws.getRange('C3').format.font={...font,italic:true,color:'#41586A'};
  ws.getRange('B3').format.rowHeight=18;
  ws.getRange('A1').format.columnWidth=2.83203125;
  const head=ws.getRangeByIndexes(4,1,1,cols);
  head.values=[s.header];
  body.values=s.rows;
  body.format.font=font;
  body.format.rowHeight=14;
  body.format.verticalAlignment='center';
  for (let j=0;j<cols;j++) {
    const field=s.header[j];
    const range=ws.getRangeByIndexes(5,j+1,rows,1);
    const longest=Math.max(...s.rows.map(row=>typeof row[j]==='string'?width(row[j]):0));
    const fieldWidth=Math.max(j===0?21:13,width(field)*1.13+6, Math.min(75,longest*1.10+3));
    range.format.columnWidth=fieldWidth;
    if(s.formats[j]){
      range.setNumberFormat(s.formats[j]);
      range.format.horizontalAlignment='right';
    } else {
      range.format.horizontalAlignment='left';
      if (longest>68 && rows<150) range.format.wrapText=true;
    }
  }
  if (rows<150) {
    for (const [k,line] of s.rows.entries()){
      const n = Math.max(...line.map(x=>typeof x==='string'?Math.ceil(width(x)/62):1));
      if(n>1)ws.getRangeByIndexes(k+5,1,1,cols).format.rowHeight=Math.min(140,16*n);
    }
  }
  const table = ws.tables.add('B5:'+last+(rows+5),true,'ResearchTable'+(i+1));
  table.style='TableStyleLight1';
  table.showFilterButton=true;
  head.format.fill='#233B50';
  head.format.font={...font,color:'#FFFFFF',bold:true};
  head.format.horizontalAlignment='center';
  head.format.verticalAlignment='center';
  head.format.rowHeight=20;
  head.format.borders={insideVertical:{style:'thin',color:'#FFFFFF'}};
  ws.freezePanes.freezeRows(5);
  ws.freezePanes.freezeColumns(2);
  const preview = await book.render({sheetName:s.name,range:'A1:'+col(Math.min(cols+1,7))+Math.min(rows+5,11),scale:1,format:'png'});
  await fs.writeFile(path.join(plan.preview,String(i+1).padStart(2,'0')+'.png'),new Uint8Array(await preview.arrayBuffer()));
}
book.recalculate();
const check=await book.inspect({kind:'table',range:plan.sheets[0].name+'!B5:G7',include:'values',tableMaxRows:3,tableMaxCols:6,maxChars:450});
console.log(check.ndjson);
const errors=await book.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!',options:{useRegex:true,maxResults:4}});
if (errors.ndjson.includes('#REF!') || errors.ndjson.includes('#DIV/0!')) throw Error(errors.ndjson);
await (await SpreadsheetFile.exportXlsx(book)).save(plan.output);
console.log(plan.output);
process.exit(0);
