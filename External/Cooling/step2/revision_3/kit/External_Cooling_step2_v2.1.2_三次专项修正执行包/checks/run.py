"""Run this package using Python 3.12. Outputs are created exclusively, never overwritten."""
import argparse,csv,hashlib,json,subprocess,sys
from pathlib import Path
from annual import read,must,audit
from winter import audit as check_winter
here=Path(__file__).resolve().parent
kit=here.parent
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,obj):
    with p.open('x',encoding='utf8') as f:json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
def verify(root,manifest,allow_lf):
    matched={};seen=set()
    for line in manifest.read_text('utf-8-sig').splitlines():
        sign,k=line.split('  ',1)
        z=(root/k).resolve()
        must(z.is_relative_to(root) and z not in seen and z.is_file(),'missing/invalid '+k)
        seen.add(z)
        if digest(z)==sign:matched[k]='exact';continue
        v=z.read_bytes().replace(b'\r\n',b'\n')
        must(allow_lf and any(hashlib.sha256(b).hexdigest()==sign for b in [v,v.replace(b'\n',b'\r\n')]),'content mismatch '+k)
        matched[k]='line_endings'
    must(matched,'empty manifest')
    return matched
def fingerprint(root):
    return {z.relative_to(root).as_posix():digest(z) for folder in ('src','configs') for z in sorted((root/folder).rglob('*')) if z.is_file() and '__pycache__' not in z.parts}
def matrix(root):
    root=root.resolve()
    def rows(f):
        with f.open('r',encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
    a=rows(kit/'templates/acceptance.csv');b=rows(root/'acceptance.csv')
    must(len(a)==len(b) and len({x['ID'] for x in b})==len(b),'matrix row count or duplicate')
    lookup={x['ID']:x for x in b};attachments={}
    for x in a:
        k=x['ID'];y=lookup[k]
        must(all(x[n]==y[n] for n in ('ID','目标','通过条件')) and y['结论']=='PASS','matrix '+k)
        for field in ('实测结果','复现命令','证据路径'):
            must(y.get(field) and y[field].strip().lower() not in ('','待填','未执行','-','na','pass','tbd','ok','todo'),k+' '+field)
        for name in y['证据路径'].split('|'):
            must(not Path(name.strip()).is_absolute(),k+" relative path required")
            path=(root/name.strip()).resolve()
            must(path.is_relative_to(root) and path.is_file() and path.stat().st_size>0 and path.name!='acceptance.csv',k+' invalid evidence')
            attachments[path.relative_to(root).as_posix()]=digest(path)
    for file in ('README.md','report.md','handoff/API.md','acceptance.csv'):
        must((root/file).is_file() and (root/file).stat().st_size>0,'missing '+file)
    return dict(ids=sorted(lookup),evidence=attachments)
def invoke(tag,*cmd):
    p=subprocess.run([sys.executable,'-B','-X','utf8',*map(str,cmd)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',errors='replace')
    put(dest/(tag+'_log.json'),dict(command=list(map(str,cmd)),stdout=p.stdout,stderr=p.stderr,exit=p.returncode))
    print(tag,p.returncode,p.stdout.strip()[-160:],p.stderr[-220:],flush=True)
    return p.returncode==0
def execute():
    result['kit']=verify(kit,kit/'SHA256SUMS.txt',False)
    result['baseline']=verify(base,kit/'reference/v211.sha256',True)
    result['source']=fingerprint(root)
    must((root/'src/cooling21.py').is_file(),'missing source')
    if cand:must(root!=base and not root.is_relative_to(base),'separate candidate required')
    jobs={}
    for k,n in (('temperature',67 if cand else 8),('supply',24)):
        f=dest/(k+'.json')
        args=['--model',root/'src'] if cand else []
        jobs[k]=invoke(k,here/(k+'.py'),base,*args,'--out',f)
        if jobs[k]:
            d=read(f)
            jobs[k]=d['ok'] is True and d['passed']==len(d['results'])==n and all(x['ok'] is True for x in d['results'].values())
    prior=next((base/'kit').glob('*/checks/check_cases.py'))
    jobs['legacy36']=invoke('legacy36',prior,'candidate','--baseline',base.parent/'revision','--model',root/'src','--module','cooling21','--out',dest/'legacy')
    if jobs['legacy36']:
        d=read(dest/'legacy/checks.json')
        jobs['legacy36']=d['passed']==d['count']==36 and d['all_passed'] and d['entry_sha256']==digest(root/'src/cooling21.py')
        # The archived tool had an off-by-one energy statistic. Integrate only minutes 1..60.
        from math import fsum
        energies={}
        for file in sorted((dest/'legacy').glob('*_*.json')):
            data=read(file)
            if isinstance(data,list) and len(data)==62:
                must([x['minute'] for x in data]==list(range(1,63)),str(file))
                energies[file.stem]=dict(kWh60=fsum(x['elec'] for x in data[:60]),switches60=sum(x['switches'] for x in data[:60]))
        must(len(energies)==20,'missing minute evidence')
        put(dest/'first60_corrected.json',energies)
    result['checks']=jobs
    must(all(jobs.values()),'failed tests, inspect individual logs')
    if release:
        prior=opt.repeat_of.resolve()
        previous=read(prior/'summary.json')
        must(prior!=dest and previous['ok'] and previous['stage']=='candidate' and previous['source']==result['source'],'need a passed fresh first run with identical candidate')
        for k in ('temperature.json','supply.json','first60_corrected.json','legacy/checks.json'):
            must(read(prior/k)==read(dest/k),'repeated case output differs '+k)
        result['year']=audit(base/'runs/02/year',opt.year.resolve())
        result['winter']=check_winter(base/'runs/02/year',opt.winter.resolve())
        result['matrix']=matrix(root)
    must(result['source']==fingerprint(root),'source changed during test')
    result['ok']=True
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--candidate',type=Path);p.add_argument('--repeat-of',type=Path);p.add_argument('--year',type=Path)
    p.add_argument('--winter',type=Path)
    opt=p.parse_args();base=opt.baseline.resolve();dest=opt.out.resolve();cand=bool(opt.candidate);release=bool(opt.repeat_of)
    if bool(opt.year)!=release or bool(opt.winter)!=release or release and not cand:p.error('final requires --candidate, --repeat-of, --year, --winter together')
    root=opt.candidate.resolve() if cand else base
    if dest.exists() or any(dest.is_relative_to(z) for z in (base,base.parent/'revision',kit,root/'src',root/'configs')):p.error('use a fresh run directory outside sources, package and baselines')
    dest.mkdir(parents=True)
    result=dict(ok=False,stage='release' if release else 'candidate' if cand else 'baseline')
    try: execute()
    except Exception as e:result['error']=type(e).__name__+' '+str(e)
    put(dest/'summary.json',result)
    print(result['stage'],result['ok'],result.get('error',''))
    sys.exit(0 if result['ok'] else 1)
