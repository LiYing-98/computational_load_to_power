"""Offline final verification. Reads only this directory. Never regenerates its own evidence."""
from pathlib import Path
import argparse,hashlib,ast,csv,json,re,collections,zlib
from decimal import Decimal as D
R=Path(__file__).resolve().parents[1]
def require(ok,why):
    if not ok:raise ValueError(why)
def sha(blob):return hashlib.sha256(blob).hexdigest()
def js(k):return json.loads((R/k).read_bytes(),parse_float=D)
def rows(k):
    with (R/k).open(encoding='utf-8-sig',newline='')as f:
        txt=list(csv.reader(f,strict=True))
    require(txt and len(set(txt[0]))==len(txt[0]) and all(len(r)==len(txt[0])for r in txt),k)
    return [dict(zip(txt[0],r))for r in txt[1:]]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--before-manifest',action='store_true');opt=ap.parse_args()
    manifest='reproducibility/files.csv'
    files={};counts=collections.Counter();links=0
    for p in sorted(R.rglob('*')):
        require(not p.is_symlink() and p.resolve().is_relative_to(R),'links out of scope')
        if not p.is_file() or '__pycache__' in p.parts:continue
        rel=p.relative_to(R).as_posix();data=p.read_bytes()
        require(bool(data),rel);files[rel]=data;counts[p.suffix]+=1
        if p.suffix=='.png':
            require(data[:8]==b'\x89PNG\r\n\x1a\n' and data[-8:-4]==b'IEND',rel)
            at=8
            while at<len(data):
                size=int.from_bytes(data[at:at+4],'big');stop=at+8+size
                require(zlib.crc32(data[at+4:stop])==int.from_bytes(data[stop:stop+4],'big'),rel)
                at=stop+4
            continue
        text=data.decode('utf-8-sig')
        if p.suffix=='.md':
            for link in re.findall(r'\]\(([^)]+)\)',text):
                if link.startswith(('https://','http://','#')):continue
                target=(p.parent/link.split('#')[0]).resolve()
                if opt.before_manifest and target==R/manifest and not target.exists():continue
                require(target.is_relative_to(R) and target.is_file(),rel+' '+link);links+=1
        elif p.suffix=='.py':ast.parse(text)
        elif p.suffix=='.csv':rows(rel)
        elif p.suffix=='.json':js(rel)
        elif p.suffix=='.jsonl':
            for l in text.splitlines():json.loads(l)
    if not opt.before_manifest:
        index=rows(manifest)
        require(len(index)==len(files)-1 and {i['path']for i in index}==set(files)-{manifest},'manifest set')
        for r in index:
            b=files[r['path']];require(len(b)==int(r['bytes']) and sha(b)==r['sha256'],r['path'])
    for rel in ['tests/rebuild.csv','tests/eol_isolation.csv']:
        for r in rows(rel):
            k=r['path'];require(sha(files[k])==r.get('sha256',r.get('repeated_sha256')),k)
    for k,h in js('tests/recheck.json')['inherited_sha256'].items():
        require(h==sha(files['results/'+k+'.csv']),k)
    t=rows('audit/acceptance.csv')
    require(len(t)==6 and {i['task']for i in t}=={'T0'+str(i)for i in range(1,7)},'tasks')
    for v in t:
        require(v['status']=='PASS' and all(k.strip() in files for k in v['evidence'].split(';')),v['task'])
    f=rows('results/freeze.csv')
    require(len(f)==12 and all(i['approver_status']=='PENDING_REVIEW' and i['evidence']in files for i in f),'scope')
    reg=rows('results/registry.csv')
    require(collections.Counter(q['grade'] for q in reg)=={'C':540,'UNSET':27}
            and all(q['default']==q['approved']=='false' for q in reg),'no approvals')
    labels=rows('results/labels.csv')
    require(len(labels)==112 and all(q['eligible_label']=='false'for q in labels),'no eligible label')
    for phase,n in [('before',4),('after',18)]:
        d='tests/'+phase+'/'
        meta=js(d+'summary.json')
        require(all(sha(files[d+k])==h for k,h in meta['receipts'].items()),phase)
        require(js(d+'original32.json')['passed']==32 and js(d+'added18.json')['passed']==n,phase)
        require(meta['review_required']==[] and len(rows(d+'replay145.csv'))==145,phase)
        require(all(r['status']=='same'and r['new_sha256']==r['old_sha256'] for r in rows(d+'replay145.csv')),phase)
    require(meta['program']=={k:sha(v)for k,v in files.items() if k.startswith('prototype/')},'planner changed')
    require(not rows('tests/differences.csv'),'history changed')
    calls=rows('tests/extra.csv');log=files['tests/extra_calls.jsonl'].decode().splitlines()
    require(len(calls)==len(log)==len(set(v['case_id']for v in calls))==62,'extra')
    for row,s in zip(calls,log):
        r=json.loads(s)
        require(r['passed'] is True and row['case_id']==r['case_id'] and row['expected']==row['actual'],row['case_id'])
        for side in ['request','response']:
            require(sha(r[side+'_utf8'].encode())==r[side+'_sha256']==row[side+'_sha256'],row['case_id'])
    before=js('reproducibility/start.json');after=js('reproducibility/end.json')
    require(before['files']==after['files'] and not after['changed'] and len(before['files'])==478,'historical pins')
    require({k for k,v in before['files'].items() if v['state']!='EXACT'}==
            {r['pinned_path']for r in rows('reproducibility/path_aliases.csv') if r['pinned_sha256']==r['local_sha256']},'aliases')
    require(all(r['json_equal'].lower()==r['byte_equal_runs'].lower()=='true' and
                sha(files[r['path']])==r['run1_sha256']==r['run2_sha256']==r['normalized_source_sha256'] for r in rows('audit/eol.csv')),'newlines')
    print('PASS',len(files),'files',dict(counts),'local links',links,'manifest',not opt.before_manifest)
if __name__=='__main__':main()
