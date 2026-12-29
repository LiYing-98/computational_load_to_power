"""Local-only research archive. Copy bytes, don't mutate any result or earlier stage."""
from pathlib import Path
import hashlib,sys,zipfile,json,io,csv,os
R=Path(__file__).resolve().parents[1]
S=R.parent
base=S.parents[1]
def select():
    for p in sorted(R.iterdir()):
        if p.is_file() and p.suffix in ('.py','.md'):yield p
    for d in ('sources/kit','output/pdf','figures','r1a','cases','evidence','results/batch_A','results/batch_B',
              'results/sensitivity','site_evidence','rho_evidence/check_01','review/verified'):
        for p in sorted((R/d).rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts and not p.name.endswith('_tracked.txt'):yield p
    for name in ('rho_evidence/README.md','review/independent.py','review/independent.json','review/bundle.py'):
        yield R/name
    for p in sorted((S/'upstream').rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts:yield p
    for d in ['run_01','run_02']:
        for name in 'windows evidence daily coverage peaks pue differences deltas'.split():
            yield S/'results'/d/(name+'.csv')
verify="""from pathlib import Path
import csv,hashlib
base=Path(__file__).resolve().parent
with (base/'files.csv').open(encoding='utf-8-sig',newline='') as f:
    rows=list(csv.DictReader(f))
if len(rows)!=len({r['archive_path'] for r in rows}):raise SystemExit('duplicate')
for row in rows:
    p=base/row['archive_path']
    if not p.resolve().is_relative_to(base) or hashlib.sha256(p.read_bytes()).hexdigest()!=row['sha256']:
        raise SystemExit('mismatch: '+row['archive_path'])
print('Verified',len(rows),'files, including',sum(x['archive_path']!=x['original_path'] for x in rows),'Windows device-name aliases')
"""
if __name__=='__main__':
    target=Path(sys.argv[1]).resolve()
    assert target.is_relative_to(R) and target.suffix=='.zip'
    target.parent.mkdir(exist_ok=True,parents=True)
    rows=[]
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        def add(name,content,original=None):
            z.writestr(name,content)
            rows.append(dict(archive_path=name,original_path=original or name,bytes=len(content),sha256=hashlib.sha256(content).hexdigest()))
        add('verify.py',verify.encode())
        add('START_HERE.md',('# JointPower R1a、R1b 独立复审\n\n先用 Python 3.12 运行 python -B verify.py 校验文件，然后打开 [复现说明](JointPower/step1/revision/README.md) 或 [中文报告](JointPower/step1/revision/output/pdf/report.pdf)。请解压到独立短路径。原包仅附早期阶段离线切片及基准表，完整权重实调需已有项目环境。运行日志含本机路径，仅供科研复核。\n').encode())
        for p in select():
            name=p.relative_to(base).as_posix()
            alias=name.replace('/aux.json','/auxiliary.json')
            add(alias,p.read_bytes(),name)
        assert len(rows)==len(set(r['archive_path'].lower() for r in rows))
        f=io.StringIO(newline='');w=csv.DictWriter(f,rows[0].keys());w.writeheader();w.writerows(rows)
        z.writestr('files.csv',f.getvalue().encode('utf-8-sig'))
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        for r in rows:assert hashlib.sha256(z.read(r['archive_path'])).hexdigest()==r['sha256']
    h=hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.sha256').write_text(h+'  '+target.name+'\n','utf8')
    print(len(rows),target.stat().st_size,h)
