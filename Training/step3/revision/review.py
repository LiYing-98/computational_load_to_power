"""Offline public-release verification. Run without -O using Python 3.10+."""
import csv,hashlib,json,sys,itertools
from pathlib import Path
from collections import Counter

def valid(condition, name):
    if not condition:
        raise ValueError(name)
def digest(p):
    m=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            m.update(b)
    return m.hexdigest()
def verify(root):
    def read(name):
        with (root/name).open(encoding='utf-8-sig',newline='') as fp:
            return list(csv.DictReader(fp,strict=True))
    files=read('PUBLIC_MANIFEST.csv')
    mf={r['path']:r for r in files}
    valid(len(files)==len(mf),'duplicate path')
    for name,item in mf.items():
        p=(root/name).resolve()
        valid(root in p.parents and p.is_file(),name)
        valid(item['sha256']==digest(p) and int(item['bytes'])==p.stat().st_size,name)
    history=read('PUBLIC_SCOPE.csv')
    local={i['path']:i['local_sha256'] for i in history}
    valid(len(history)==len(local)==157,'local coverage')
    for r in history:
        valid(r['public_sha256']==mf[r['path']]['sha256'] and r['local_sha256']==mf[r['path']]['local_sha256'],r['path'])
    old=read('reproducibility/outputs.csv')
    valid(len(old)==155 and all(local[r['path']]==r['sha256'] for r in old),'original manifest')
    receipt=json.loads((root/'reproducibility/receipt.json').read_text(encoding='utf-8-sig'))
    valid(receipt['manifest_sha256']==local['reproducibility/outputs.csv'],'receipt')
    valid(receipt['status']=='completed_with_blockers' and receipt['tasks']['R05']=='BLOCKED','R05')
    rb=read('reproducibility/rebuild.csv')
    valid(len(rb)==109 and all(r['actual_sha256']==r['replay_sha256']==local[r['path']] and r['state']=='identical' for r in rb),'original rebuild')
    checks=read('audit/rechecks.csv')
    valid(len(checks)==5400 and all(r['status']=='PASS' for r in checks),'check register')
    for row in read('results/observations.csv'):
        valid(row['evidence'] in mf,row['figure_id'])
    for row in read('reports/changes.csv')+read('results/decisions.csv'):
        valid(row['evidence'] in mf and row['row_key'] and any(k+row['figure_id']+'.png' in mf for k in ('figures/','figures/atlas/')),row['figure_id'])
    for row in history:
        if row['change']=='unchanged':valid(row['public_sha256']==row['local_sha256'],row['path'])
    parts=read('web/parts.csv')
    names={r['file'] for r in parts}
    valid(len(names)==len(parts) and names=={k for k,v in mf.items() if v['change']=='part'},'part files')
    valid({p['table'] for p in parts}=={p for p in local if p.endswith('.csv') and int(mf[p]['bytes'])>450000},'large tables')
    counts={}
    for name,slices in itertools.groupby(parts,key=lambda p:p['table']):
        valid(name not in counts,name)
        n=0
        with (root/name).open(encoding='utf-8-sig',newline='') as fp:
            table=csv.reader(fp,strict=True)
            header=next(table)
            for r in slices:
                short=r['file']
                valid(int(r['first'])==n+1,short)
                with (root/short).open(encoding='utf-8-sig',newline='') as sp:
                    child=csv.reader(sp,strict=True)
                    valid(next(child)==header,short)
                    for record in child:
                        n+=1
                        valid(record==next(table,None) and len(record)==len(header),(name,n))
                valid(int(r['last'])==n and n-int(r['first'])+1==int(r['rows']),short)
            valid(next(table,None) is None,name)
        counts[name]=n
    valid(len(counts)==16 and counts['results/scale/windows.csv']==47418,'fragment coverage')
    # Validate web extracts against their full parents. Row order is intentionally preserved.
    for row in read('web/extracts.csv'):
        data=read(row['table'])
        filters=json.loads(row['filter_json'])
        subset=[r for r in data if all(r[c] in vals for c,vals in filters.items())]
        valid(len(subset)==int(row['rows']) and subset==read(row['file']),row['file'])
    import science_checks
    science=science_checks.check(root)
    valid(science['public_checks']=='PASS','scientific review')
    return dict(status='PASS',public_files_including_manifest=len(mf)+1,source_files=len(local),
        public_changes=dict(Counter(x['change'] for x in history)),rechecks=len(checks),rebuild_count=len(rb),
        split_tables=len(counts),parts=len(parts),records=sum(counts.values()),science=science)
if __name__=='__main__':
    valid(sys.flags.optimize==0,'Please run without optimization')
    print(json.dumps(verify(Path(__file__).resolve().parent),ensure_ascii=True,indent=2,default=str))
