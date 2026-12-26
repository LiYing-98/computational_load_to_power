"""Read-only Step4 checks for the public companion and the data it indexes."""
import csv,gzip,hashlib,io,json,sys
from collections import defaultdict,Counter
from pathlib import Path
import science_checks

def require(ok,where):
    if not ok:raise ValueError(str(where))

def rows(file):
    with file.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def sha(data):return hashlib.sha256(data).hexdigest()
def verify(root):
    files=rows(root/'PUBLIC_MANIFEST.csv')
    inv={i['path']:i for i in files}
    require(len(inv)==len(files),'duplicate path')
    for name,row in inv.items():
        file=(root/name).resolve()
        require(root in file.parents and file.is_file() and '.runtime' not in file.parts[len(root.parts):],name)
        data=file.read_bytes()
        require(len(data)==int(row['bytes']) and sha(data)==row['sha256'],name)
    scope=rows(root/'PUBLIC_SCOPE.csv')
    orig={r['path']:r['sha256'] for r in rows(root/'reproducibility/local_outputs.csv')}
    orig['reproducibility/outputs.csv']=sha((root/'reproducibility/local_outputs.csv').read_bytes())
    require(len(scope)==len(orig)==219 and orig['reproducibility/outputs.csv']=='73680d5a2dac7189b2649dab1b43ae8a85fe27111392ad20f5cd002f43f43d42','local manifest')
    for item in scope:
        name=item['path']
        require(item['local_sha256']==orig[name] and item['public_sha256']==inv[name]['sha256'],name)
        require((item['change']=='unchanged')==(item['local_sha256']==item['public_sha256']),name)
    require(Counter(i['change'] for i in scope)==dict(unchanged=216,review_entry=1,path_aliases=1,web_manifest=1),'scope')
    main=rows(root/'reproducibility/outputs.csv')
    require(len(main)==218 and all(inv[r['path']]['sha256']==r['sha256'] for r in main),'delivered inventory')
    checks=rows(root/'audit/rechecks.csv');tasks=rows(root/'audit/acceptance.csv')
    require(len(checks)==405 and all(r['status']=='PASS' for r in checks),'historical checks')
    require(len(tasks)==10 and {r['task'] for r in tasks}=={'T%02d'%i for i in range(10)} and all(r['status']=='PASS' and (root/r['evidence']).is_file() for r in tasks),'acceptance')
    tab=defaultdict(list)
    parts=rows(root/'web/parts.csv')
    for r in parts:tab[r['source']].append(r)
    require(set(tab)=={n for n in orig if n.endswith('.csv.gz') or (n.endswith('.csv') and int(inv[n]['bytes'])>450000)},'parts coverage')
    total=0
    for name,batch in tab.items():
        opener=gzip.open if name.endswith('.gz') else open
        with opener(root/name,'rb') as src:
            hdr=src.readline()
            n=0
            for j,r in enumerate(batch,1):
                part=(root/r['file']).read_bytes();body=part[len(hdr):]
                require(len(part)==int(r['bytes'])<=410000 and sha(part)==r['sha256'],r['file'])
                require(part.startswith(hdr) and body==src.read(len(body)),r['file'])
                count=sum(1 for _ in csv.reader(io.StringIO(body.decode('utf8'),newline='')))
                require(int(r['part'])==j and int(r['start_row'])==n+1 and count==int(r['rows']) and 0<count<=2000,r['file'])
                n+=count
                require(int(r['end_row'])==n,r['file'])
            require(not src.read(1),name)
            total+=n
    selected=rows(root/'web/extracts.csv')
    for item in selected:
        rules=json.loads(item['filter_json'])
        with (root/item['table']).open(encoding='utf-8-sig',newline='') as f:
            source=[r for r in csv.DictReader(f) if all(r[k] in v for k,v in rules.items())]
        require(source==rows(root/item['file']) and len(source)==int(item['rows']),item['file'])
    return dict(status='PASS',manifest_files=len(inv),formal_files=len(scope),parts=len(parts),tables=len(tab),rows=total,extracts=len(selected),historical_checks=len(checks),tasks=len(tasks),science=science_checks.check(root))

if __name__=='__main__':
    print(json.dumps(verify(Path(__file__).resolve().parent),ensure_ascii=False,indent=2))
