"""For an authorized target computer with an offline runtime and an approved local model source.
This only runs acceptance probes, without sending any data. Operate from the extracted review directory.
"""
from pathlib import Path
import os,sys,subprocess,time,shutil,json,platform,argparse
T=Path(__file__).resolve().parent
sys.path.insert(0,str(T))
from base import sha,js,rows,write,dump
from pack import assemble
from runtime import check
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--source',type=Path,required=True,help='local authorized files with the original relative paths')
 p.add_argument('--kit',type=Path,required=True)
 p.add_argument('--port',type=Path,required=True,help='fresh PORT with only the rt/ directory')
 p.add_argument('--full',action='store_true')
 p.add_argument('--generate',action='store_true')
 p.add_argument('--review',type=Path,default=T.parent)
 x=p.parse_args();v=x.review.resolve();s=x.source.resolve();k=x.kit.resolve();d=x.port.resolve()
 if not __debug__ or d.is_relative_to(s) or s.is_relative_to(d) or d.is_relative_to(v):raise ValueError('separate PORT and keep assertions enabled')
 if not (d/'rt/python.exe').is_file() or any(a.name!='rt' for a in d.iterdir()):raise ValueError('use fresh PORT with approved rt directory')
 rt=d/'rt';check(rt,v/'environment/runtime.csv')
 for rel in ('plan/annual_pairs.csv','handover/models/LB_artifacts.csv'):
  if sha(k/rel)!=next(q['sha256'] for q in rows(v/'evidence/archive/received.csv') if q['path']==rel):raise ValueError('expected KIT table')
 rec=[];kind='B' if x.generate else 'A'
 for name in [kind,'fixture']:assemble(v/'portable'/(name+'.csv'),s,d/'独立 核验')
 from isolate import stage
 for task in ['A','smoke']+(['matrix'] if x.full else [])+(['B'] if x.generate else []):
  # Files were assembled and checked against the review manifest, no original sources are read by the predictor.
  start=time.time();tag=task+'_device'
  rc=stage(d,s,k,v,'独立 核验',task,tag)
  f=d/'runs'/tag/'receipt.json'
  info=js(f);out=f.parent/'out'
  tests=rows(out/'annual_pairs.csv') if task in ('matrix','smoke') else rows(out/'review/api_live.csv')
  rec.append(dict(probe=task,scope='请填写设备与授权编号，勿填个人信息',system=platform.platform(),cpu=platform.machine(),python=platform.python_version(),exit=rc,elapsed_s=time.time()-start,checks=len(tests),passed=sum(t['status']=='PASS' for t in tests),status='PASS' if rc==0 and all(t['status']=='PASS' for t in tests) else 'FAIL',receipt=sha(f),socket_events=info['network'],denied=len(info['denied']),foreign=len(info['foreign']),run_ids=' '.join(sorted(set(t.get('run_id','') for t in tests)))))
  write(d/'device_return.csv',rec)
 if any(r['status']!='PASS' for r in rec):raise SystemExit(1)
if __name__=='__main__':main()
