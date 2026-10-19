import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const mainWork = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(mainWork, '.runtime', 'loader.cjs'));
const { Workbook, SpreadsheetFile, FileBlob } = await import(pathToFileURL(require.resolve('@oai/artifact-tool')).href);
const job = JSON.parse(await fs.readFile(process.argv[2], 'utf8'));
const root = path.resolve(job.workRoot);
function guard(name) {
  const resolved = path.resolve(name);
  if (resolved !== root && !resolved.startsWith(root + path.sep)) throw new Error('workbook output escape');
  return resolved;
}
const output = guard(job.output);
const previewRoot = guard(job.previewRoot);
if (job.mode === 'read_only_preview') {
  const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(output));
  await fs.mkdir(previewRoot, { recursive: true });
  for (const request of job.ranges) {
    const preview = await workbook.render({ sheetName: request.sheet, range: request.range, scale: 1, format: 'png' });
    await fs.writeFile(guard(request.path), new Uint8Array(await preview.arrayBuffer()));
  }
  console.log(JSON.stringify({ output, mode: 'read_only_preview', previews: job.ranges.length }));
} else {
const workbook = Workbook.create();
for (const spec of job.sheets) {
  const sheet = workbook.worksheets.add(spec.name);
  sheet.showGridLines = false;
  const rows = [spec.columns, ...spec.rows].map(row => row.map(value =>
    typeof value === 'string' && value.startsWith('=') ? "'" + value : value));
  sheet.getRangeByIndexes(0, 0, rows.length, spec.columns.length).values = rows;
  const area = sheet.getRangeByIndexes(0, 0, rows.length, spec.columns.length);
  area.format.font = { name: 'Arial', size: 10, color: '#20262E' };
  area.format.verticalAlignment = 'center';
  area.format.wrapText = true;
  const widths = spec.columns.map((name, ci) => {
    const textLengths = spec.rows.map(row => typeof row[ci] === 'string' ? row[ci].length : 0);
    const maximum = Math.max(0, ...textLengths);
    return name === 'paper_row_id' ? 100 : name === 'run_key' ? 520
      : name === 'diag_model_id' || name === 'model_id' ? 420
      : maximum > 100 ? 380 : Math.max(180, Math.min(300, name.length * 5.4));
  });
  for (let ci = 0; ci < spec.columns.length; ci++) {
    sheet.getRangeByIndexes(0, ci, rows.length, 1).format.columnWidthPx = widths[ci];
    const numeric = spec.rows.some(row => typeof row[ci] === 'number');
    if (numeric) sheet.getRangeByIndexes(1, ci, Math.max(1, spec.rows.length), 1).setNumberFormat('0.###############');
    else sheet.getRangeByIndexes(1, ci, Math.max(1, spec.rows.length), 1).setNumberFormat('@');
  }
  for (let ri = 0; ri < rows.length; ri++) {
    const lines = Math.max(...rows[ri].map((value, ci) =>
      Math.ceil(String(value ?? '').length / Math.max(10, Math.floor(widths[ci] / 7)))));
    sheet.getRangeByIndexes(ri, 0, 1, spec.columns.length).format.rowHeightPx = Math.max(28, Math.min(510, lines * 15 + 10));
  }
  const header = sheet.getRangeByIndexes(0, 0, 1, spec.columns.length);
  header.format.fill = '#253B53';
  header.format.font = { name: 'Arial', size: 10, bold: true, color: '#FFFFFF' };
  header.format.horizontalAlignment = 'center';
  sheet.freezePanes.freezeRows(1);
  if (spec.columns[0] === 'paper_row_id') sheet.freezePanes.freezeColumns(1);
}
workbook.recalculate();
await fs.mkdir(path.dirname(output), { recursive: true });
if (job.render) {
  await fs.mkdir(previewRoot, { recursive: true });
  for (const spec of job.sheets) {
    const count = Math.min(spec.columns.length, 5);
    const end = String.fromCharCode(64 + count);
    const preview = await workbook.render({ sheetName: spec.name, range: `A1:${end}${Math.min(6, spec.rows.length + 1)}`, scale: 1, format: 'png' });
    const filename = path.basename(output, '.xlsx') + '--' + spec.name + '--' + path.basename(path.dirname(output)) + '.png';
    await fs.writeFile(path.join(previewRoot, filename), new Uint8Array(await preview.arrayBuffer()));
  }
}
const inspection = await workbook.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#SPILL!',
  options: { useRegex: true, maxResults: 10 }, maxChars: 1000 });
const blob = await SpreadsheetFile.exportXlsx(workbook);
await blob.save(output);
// Write completion only after every save is awaited. Python independently
// verifies all exported cells; any post-export Windows native abort stays in QA.
console.log(JSON.stringify({ output, sheets: job.sheets.length, inspection: inspection.ndjson }));
}
