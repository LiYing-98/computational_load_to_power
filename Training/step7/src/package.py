"""Offline release check and reproducible relative-path ZIP for Step7 review."""
from study import *
import zipfile,re,gzip,io,tempfile,subprocess
root=Path(__file__).resolve().parents[1]
def check(ok,what):
    if not ok:raise ValueError(str(what))
def validate(r):
    check(load(r/'audit/start.json')==load(r/'audit/end.json'),'prior versions')
    check(sha(r/'audit/protocol.md')==load(r/'audit/protocol_lock.json')['protocol_sha256_at_registration'],'protocol')
    check(load(r/'audit/workspace.json')['short_status_identical'] and len(rows(r/'audit/input_index.csv'))==97,'origin')
    for i in rows(r/'audit/reproduced.csv'):
        k=i['path'].split(' [content]')[0];f=r/k
        check(i['identical']=='True'and i['sha256']==(hashlib.sha256(gzip.decompress(f.read_bytes())).hexdigest() if k!=i['path'] else sha(f)),k)
    check(len(rows(r/'audit/reproduced.csv'))==121,'repeat')
    for k,v in load(r/'parameters/version.json')['tables'].items():check(sha(r/'parameters'/k)==v,k)
    for t in ('hist','independent'):
        for k,v in load(r/f'audit/{t}_lock.json').items():
            if (r/'audit'/k).is_file():check(sha(r/'audit'/k)==v,k)
            else:
                key='Training/step4/revision_2/results/m/'+k
                check(any(d['path']==key and d['sha256']==v for d in rows(r/'audit/input_index.csv')),key)
                check(any(d['source']==key and d['sha256']==v and d['output_sha256']==sha(r/'parameters'/k)
                          for d in rows(r/'audit/engine_parameters.csv')),k)
    for m in r.rglob('*.md'):
        if 'review'in m.relative_to(r).parts:continue
        for k in re.findall(r'\]\(([^)]+)\)',m.read_text(encoding='utf-8-sig')):
            if k.startswith(('https://','http://','#')):continue
            z=(m.parent/k.split('#')[0]).resolve()
            check(z.is_relative_to(r) and z.exists(),(m.name,k))
    for source,num in dict(workload=46,workload_cases=6,windows=390,scores=234,capacity=792,coverage=544,calendar=1525,decisions=16).items():
        check(len(rows(r/f'results/{source}.csv'))==num,source)
    check([z['task']for z in rows(r/'audit/acceptance.csv')]==['T%02d'%u for u in range(1,8)],'task scope')
    figs=rows(r/'figures/index.csv')
    check(len(figs)==11 and {t['figure'] for t in figs}=={p.name for p in (r/'figures').glob('*.png')},'figures')
    for z in figs:
        check(all((r/t).is_file()for t in [z['program']]+z['source'].split(';')),z)
    for k in ('paired_differences','score_differences','rails_check'):
        check(len(rows(r/f'audit/{k}.csv'))==dict(paired_differences=390,score_differences=138,rails_check=36)[k],k)
    result=load(r/'tests/blackbox/results.json')
    check(result['entry_sha256']==sha(r/'prototype/run.py') and result['passed']==result['total']==39,'blackbox')
    for item in result['cases']:
        for tag,suffix in [('input','in'),('reply','out')]:
            check(sha(r/'tests/blackbox'/(item['id']+'.'+suffix))==item[tag+'_sha256'],item['id'])
    old=rows(r/'tests/legacy_checks.csv')
    check(len(old)==62 and all(t['passed']=='True'for t in old),'legacy')
    qa=load(r/'tests/extra.json')
    check(len(qa)==23 and all(x['passed']and hashlib.sha256(x[a].encode()).hexdigest()==x[b] for x in qa for a,b in [('request_utf8','input_sha256'),('response_utf8','output_sha256')]),'extra')
    check(load(r/'tests/cal_independent.json')['status']=='PASS','calendar')
    for k,v in load(r/'tests/cal_run.json')['files_sha256'].items():check(sha(r/k)==v,k)
    for m in r.rglob('*.csv'):
        if 'review'in m.relative_to(r).parts:continue
        with m.open(encoding='utf-8-sig',newline='')as h:
            lines=csv.reader(h);names=next(lines)
            check(len(set(names))==len(names) and all(len(row)==len(names) for row in lines),m.name)
    for z in (r/'results/cal_annual').glob('*.csv.gz'):
        with gzip.open(z,'rt',encoding='utf-8-sig',newline='')as h:
            it=csv.reader(h);header=next(it);n=0
            for x in it:n+=1;check(len(x)==len(header),z.name)
            hours=8760 if '2027'in z.name else 8784
            if '_q15.'in z.name:check(n==hours*4,z.name)
            if '_hour.'in z.name:check(n==hours,z.name)
            if '_rolling.'in z.name:check(n==hours*4-3,z.name)
def build(dest):
    check(not dest.is_relative_to(root) and not dest.exists(),'use a new external directory')
    validate(root)
    listing=[]
    for z in sorted(root.rglob('*')):
        if not z.is_file():continue
        p=z.relative_to(root)
        if p.parts[0]=='review' or '__pycache__'in p.parts or z.suffix in ('.pyc','.pyo') or z.name in ('.DS_Store','Thumbs.db'):continue
        check(z.resolve().is_relative_to(root) and not z.is_symlink() and z.stat().st_size>0,p)
        check(p.parts[0] in ['.gitattributes','README.md','audit','examples','figures','prototype','reports','results','tests','parameters','src'],p)
        check(z.suffix.lower() not in ('.zip','.exe','.dll','.env','.log'),p)
        if z.suffix!='.png':
            content=gzip.decompress(z.read_bytes()) if z.suffix=='.gz'else z.read_bytes()
            check(not re.search(rb'(?i)(?:[a-z]:[\\/]+(?:users|agent|my_work)[\\/]|/(?:home|users)/\w+)',content),p)
        listing.append(dict(path=p.as_posix(),bytes=z.stat().st_size,sha256=sha(z)))
    dest.mkdir(parents=True)
    packet=dest/'Training_step7_review.zip';files=dest/'files.csv'
    save(files,listing)
    with zipfile.ZipFile(packet,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=7)as out:
        for rec in listing:
            info=zipfile.ZipInfo(rec['path'],date_time=(2026,12,28,0,0,0))
            info.create_system=3;info.external_attr=0o100644<<16
            out.writestr(info,(root/rec['path']).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=7)
    (dest/'SHA256SUMS').write_bytes(''.join(f'{sha(z)}  {z.name}\n'for z in (packet,files)).encode())
    with zipfile.ZipFile(packet)as z,tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp).resolve()
        check(z.namelist()==[d['path']for d in listing] and z.testzip() is None,'ZIP CRC')
        for n in z.namelist():check((target/n).resolve().is_relative_to(target)and 'review'not in Path(n).parts,n)
        z.extractall(target)
        for d in listing:
            check(sha(target/d['path'])==d['sha256'] and (target/d['path']).stat().st_size==d['bytes'],d['path'])
        validate(target)
        with tempfile.TemporaryDirectory()as cwd:
            for x in load(target/'tests/extra.json'):
                p=subprocess.run([sys.executable,'-B',target/'prototype/run.py','-'],input=x['request_utf8'].encode(),cwd=cwd,capture_output=True,check=True)
                check(hashlib.sha256(p.stdout).hexdigest()==x['output_sha256'],x['case_id'])
    print('PASS',len(listing),'entries',packet.stat().st_size,'bytes',sha(packet))
if __name__=='__main__':
    q=argparse.ArgumentParser();q.add_argument('--out',required=True,type=Path)
    build(q.parse_args().out.resolve())
