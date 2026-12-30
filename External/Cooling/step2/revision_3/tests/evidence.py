"""Reconcile the untouched input bundle, final sources and each evidence tree."""
import sys,hashlib,json,csv,gzip,os,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
os.chdir(root)
from math import isclose,fsum
def get(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p,unzip=False):
 with (gzip.open if unzip else open)(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify():
 k=next(Path('kit').glob('*/START_HERE.md')).parent
 z=Path(k.name+'.zip')
 with zipfile.ZipFile(z) as f:
  for item in f.namelist():assert f.read(item)==(Path('kit')/item).read_bytes()
 assert sha(z)=='764965f99c7fe0666fbb9e33a35fad2e8870289895bfb06943dfd11d2128f164'
 versions={}
 for name,stage in [('before','baseline'),('control','baseline'),('candidate2','candidate')]:
  entry=get('runs/'+name+'/summary.json')
  assert entry['ok'] and entry['stage']==stage and len(entry['kit'])==15 and len(entry['baseline'])==10 and all(entry['checks'].values())
  for tag,n in [('temperature',8 if stage=='baseline' else 67),('supply',24),('legacy/checks',36)]:
   a=get('runs/'+name+'/'+tag+'.json');assert a['passed']==n
   if name=='control':assert a==get('runs/before/'+tag+'.json')
  versions[name]=entry['source']
 source=versions['candidate2']
 assert source=={p.as_posix():sha(p) for q in ('src','configs') for p in sorted(Path(q).rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
 assert get('runs/annual_logs/completed.json')['source']==source
 assert get('runs/old_wave/summary.json')['sha256']==versions['before']['src/cooling21.py']
 audited={}
 for folder in ['directed','confirm','history_02','reckon2','joint_05','annual_audit']:
  path='runs/'+folder+'/summary.json'
  s=get(path);assert s['ok'] is True and s['source']==source,folder
  audited[path]=sha(path)
 for p in Path('runs/directed').glob('*'):
  assert sha(p,p.suffix=='.gz')==sha(Path('runs/confirm')/p.name,p.suffix=='.gz'),p
 h=get('runs/history_02/summary.json')
 assert h['passed']==dict(unit=23,physics=18,switch=17,supplement=16,interface=16,offsets=2,edge=22,season=6,legacy36=36)
 assert h['mapping_rows']==156 and h['edge_checks']==9356 and h['transient_max_error']==0
 assert not get('runs/history_01/summary.json')['ok']
 assert get('runs/reckon2/summary.json')['checks']==14508
 a=get('runs/annual_audit/legacy_tables.json')
 assert a['rows']==175248 and a['tables']==12 and all(x['max_abs']==0 and x['numeric_text_differences']==0 for x in a['details'].values())
 d=get('runs/directed/summary.json')
 assert d['single_edits']==11 and d['endpoints']==48 and d['calls']==555
 for pol in ['fixed','capacity']:
  wave=get('runs/old_wave/summary.json')[pol]
  for key,v in wave.items():assert isclose(d['waves'][pol+'/legacy'][key],v,abs_tol=1e-6,rel_tol=1e-9)
  assert [d['waves'][pol+'/'+t]['switches'] for t in ['legacy','extended','moved']]==[59,0,59]
 j=get('runs/joint_05/summary.json')
 assert sum(v['file_cells_checked'] for v in j['routes'].values())==2340
 for n,l in [('cuts',10),('gaps',8),('mismatches',10),('routes',12)]:assert len(j[n])==l
 assert get('runs/joint_05/archive/summary.json')['passed']
 gate=get('preservation.json');assert gate['ok'] and gate['protected_files']==21394 and gate['same_original_status']
 return dict(ok=True,source=source,summaries=audited,zip_sha256=sha(z),independent_repeat=True,calls=d['calls'],uncompressed_trace_sha256=sha('runs/confirm/trace.jsonl.gz',True),protected=gate['protected_files'])
if __name__=='__main__':
 report=verify()
 with Path(sys.argv[1]).open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
 print('Evidence OK',len(report['source']),len(report['summaries']),report['calls'])
