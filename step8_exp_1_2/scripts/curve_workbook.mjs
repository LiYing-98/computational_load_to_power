import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

// The registered bundle keeps node_modules beside bin. Resolve from the supplied node runtime.
const loader = createRequire(path.join(path.dirname(process.execPath), '..', 'loader.cjs'));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(loader.resolve('@oai/artifact-tool')).href);
const job = JSON.parse(await fs.readFile(process.argv[2], 'utf8'));
const workbook = Workbook.create();
let number = 0;
for (const [name, { cols, rows }] of Object.entries(job.sheets)) {
  const sheet = workbook.worksheets.add(name);
  const area = sheet.getRangeByIndexes(0, 0, rows.length + 1, cols.length);
  area.values = [cols, ...rows];
  sheet.showGridLines = false;
  area.format.font = { name: 'Arial', size: 10, color: '#222E39' };
  const header = sheet.getRangeByIndexes(0, 0, 1, cols.length);
  if (rows.length) {
    const table = sheet.tables.add(area, true, 'ExpTable' + (++number));
    table.style = 'TableStyleMedium2';
  }
  header.format.font = { name: 'Arial', size: 10, color: '#FFFFFF', bold: true };
  header.format.fill = '#27435C';
  header.format.horizontalAlignment = 'center';
  header.format.rowHeightPx = 31;
  for (let ci = 0; ci < cols.length; ci++) {
    let maxLength = 0;
    for (const row of rows) {
      if (typeof row[ci] === 'string') {
        const displayLength = row[ci].length + (row[ci].match(/[^\x00-\xff]/g) || []).length;
        maxLength = Math.max(maxLength, displayLength);
      }
    }
    const col = cols[ci];
    const width = Math.min(col === '含义' ? 770 : 540, Math.max(100, 8 * Math.max(col.length + 3, maxLength + 1)));
    sheet.getRangeByIndexes(0, ci, rows.length + 1, 1).format.columnWidthPx = width;
    if (!rows.length) continue;
    const data = sheet.getRangeByIndexes(1, ci, rows.length, 1);
    if (col === '含义') {
      data.format.wrapText = true;
      data.format.rowHeightPx = maxLength * 8 > width ? 40 : 25;
    }
    if (/^(rho_request|rho_actual_concurrency|rho_concurrency|rho_output_token|k_power|k_hat|k_(q10|q90|median)|r_B|fill_ref|fill_point|rho_(min|max)|k_(min|max))$/.test(col)) {
      data.setNumberFormat('0.00%');
    } else if (rows.some(row => typeof row[ci] === 'number' && !Number.isInteger(row[ci]))) {
      data.setNumberFormat('0.0000');
    }
  }
  sheet.freezePanes.freezeRows(1);
}
workbook.recalculate();
for (const [name, { cols, rows }] of Object.entries(job.sheets)) {
  const last = String.fromCharCode(64 + Math.min(cols.length, 6));
  const range = 'A1:' + last + Math.min(8, rows.length + 1);
  await workbook.inspect({ kind: 'region', sheetId: name, range, maxChars: 420 });
  const preview = await workbook.render({ sheetName: name, range, scale: 1, format: 'png' });
  const safeName = name.replace(/[^\p{L}\p{N}_.-]+/gu, '_');
  await fs.writeFile(path.join(job.preview, safeName + '.png'), new Uint8Array(await preview.arrayBuffer()));
}
const result = await SpreadsheetFile.exportXlsx(workbook);
await result.save(job.output);
console.log('EXPORTED_AND_RENDERED');
