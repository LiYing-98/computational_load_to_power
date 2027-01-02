"""Compare sealed outputs only after the isolated trials. No interpreter or model imports from either tree."""
from base import *
from collections import defaultdict, Counter
from math import isfinite
def compare(name,origin,pred,run):
 a,b=(js(p/'summary.json') for p in (origin,pred));ed={};r={}
 assert a.keys()==b.keys() and a['run_id']!=b['run_id']
 for key,x in a.items():
  y=b[key]
  if key=='run_id':continue
  if isinstance(x,float):
   err=abs(x-y);assert isfinite(y) and err<=(1e-10 if key in ('pue','load_factor') else max(1e-6,abs(x)*1.e-9)),(key,err)
   ed[key]=err
  else:assert x==y,(key,x,y)
 seals=js(pred/'seal.json');cp=js(pred/'complete.json')
 assert sha(pred/'seal.json')==cp['seal'] and cp['status']=='complete' and cp['version']=='JP2R-state-4' and cp['run_id']==b['run_id']
 assert all(sha(pred/k)==s for k,s in seals.items())
 physical=('quarter.csv','hour.csv','day.csv','month.csv','segments.csv.gz','training.json')
 same=sum(sha(origin/f)==seals[f] for f in physical)
 for f in ('binding.json','input.json'):
  l,m=js(origin/f),js(pred/f)
  if f=='binding.json':
   for k in ('dependencies',):assert l[k]==m[k]
   assert l['lock']['history']==m['lock']['history']
   r['history']=l['lock']['history'];r['dependency_count']=len(l['dependencies'])
  else:assert l['files']==m['files']
 r.update(trial=run,test_id=name,execution='portable',LAB_id=a['run_id'],PORT_id=b['run_id'],fields=len(a)-1,quarters=b['quarters'],entry_kWh=b['center_kWh'],peak=b['peak_15m_kW'],pue=b['pue'],version=b['business_version'],seal=cp['seal'],max_abs=max(ed.values()),physical_byte_matches=same,status='PASS')
 for k,v in ed.items():
  if k.endswith('_kWh') or k in ('pue','load_factor','peak_15m_kW'):r[k+'_diff']=v
 return r
def review(port,o,v):
 dst=v/'portable';env=v/'environment';e=dst/'evidence'
 e.mkdir(parents=True,exist_ok=True)
 evidence={};files=defaultdict(set);modules=defaultdict(set);native=defaultdict(set);comparison=[];results=[];paircheck=[]
 pairs={r['test_id']:r for r in rows(v/'annual_pairs.csv')}
 for tag in ('a2','a36','b1','missing2','repaired','ep1','中文B','中文C'):
  d=(port/'离线 重建' if tag.startswith('中文') else port)/'runs'/tag
  rec=js(d/'receipt.json');out=d/'out';evidence[tag]=rec
  assert rec['instrumentation'] and not any(rec[k] for k in ['network','denied','foreign','exit'])
  logs=[js(f) for f in (d/'logs').glob('*.json')]
  rec['blocked_optional_children']=[]
  rec['traces']=[]
  for z in logs:
   assert z['exe']=='PORT/rt/python.exe' and all(p.startswith(('ROOT','PORT/')) for p in z['sys_path'])
   assert z['native'] and not any(p.startswith(('EXTERNAL','unavailable')) for p in z['native'])
   rec['blocked_optional_children']+=z.get('blocked_processes',[])
   rec['traces'].append(dict(cwd=z['cwd'],pid=z['pid'],sys_path=z['sys_path'],exe=z['exe'],module_count=len(z['modules']),native=len(z['native']),open_count=len(z['opened']),trace_sha256=sha(d/'logs'/f"{z['pid']}.json")))
   for p in z['opened']:
    if p.startswith('ROOT/') and '/scratch/' not in p:files[p[5:]].add(tag)
   for k,p in z['modules'].items():
    if p.startswith('ROOT/'):files[p[5:]].add(tag)
    modules[(k,p)].add(tag)
   for p in z['native']:
    if p.startswith('ROOT/'):files[p[5:]].add(tag)
    if p.startswith('OS/') and 'system32/' not in p.lower():p='OS/vendor-or-system-extension'
    native[p].add(tag)
  if tag in ('a36','中文B'):
   data=rows(out/'annual_pairs.csv')
   assert len(data)==(36 if tag=='a36' else 1)
   for m in data:
    n=m['test_id'];q=pairs[n]
    assert m['status']==q['status']=='PASS' and all(q[k]==m[k] for k in ('L','B','input_sha256','L_input_sha256','B_input_sha256','business_sha256','L_sha256','B_sha256','fit_id','candidate_id','rho_exec','quarters','k_raw','k_used','used_W','precap_W','ref_W','state_version','actual_L','actual_B'))
    comparison.append(compare(n,o/'matrix/annual'/n,out/n,tag))
   if tag=='a36':write(dst/'annual_pairs.csv',data)
  elif tag=='missing2':
   z=js(out/'preflight.json');assert len(z)==3 and all('FileNotFoundError' in u['weight_issues']['L1'] and not u['readiness']['instance_metering_ready'] for u in z.values())
   dump(e/'L1_omission.json',z)
  elif tag=='ep1':dump(env/'portable.json',js(out/'probe.json'))
  else:
   for line in rows(out/'review/api_live.csv'):
    assert line['status']=='PASS';results.append(dict(trial=tag,**line))
   records=js(out/'chain_summary.json')
   assert len(records)==(2 if tag=='b1' else 1) and all(i['status']=='PASS' and int(i['matched_files'])==12 for i in records)
   dump(e/(tag+'.json'),records)
   for p in sorted(out.iterdir()):
    if p.is_dir() and (p/'complete.json').is_file():comparison.append(compare(p.name,o/'chain/r1'/p.name,p,tag))
  print(tag,'validated',len(comparison))
 assert len(comparison)==48 and len({x['PORT_id'] for x in comparison})==48
 dump(e/'trials.json',evidence);write(dst/'api_checks.csv',results);write(dst/'comparison.csv',comparison)
 write(dst/'access.csv',[dict(path=p,trials=','.join(sorted(c))) for p,c in sorted(files.items())])
 write(env/'modules.csv',[dict(module=m,path=p,trials=','.join(sorted(c))) for (m,p),c in sorted(modules.items())])
 write(env/'native.csv',[dict(path=p,trials=','.join(sorted(c)),source='系统或企业系统组件，不复制' if p.startswith('OS/') else '受控运行树，按平台另审原生依赖') for p,c in sorted(native.items())])
 info={};known=set()
 for name in ('A','B','fixture'):
  r=rows(dst/(name+'.csv'));known.update(x['path'] for x in r)
  for x in r:
   hit=','.join(sorted(files.get(x['path'],[])))
   x['observed_in']=hit
   if not hit:x.update(classification='待确认',missing_effect='本轮未见打开，保留为兼容来源或包完整性，未证明可删')
  write(dst/(name+'.csv'),r)
  info[name]=dict(files=len(r),bytes=sum(int(x['size']) for x in r),unique_content_bytes=sum({x['sha256']:int(x['size']) for x in r}.values()),observed=sum(bool(x['observed_in']) for x in r),classification={k:dict(n=len(t),bytes=sum(int(x['size']) for x in t)) for k in set(x['classification'] for x in r) if (t:=[x for x in r if x['classification']==k])})
 runtime=rows(env/'runtime.csv');info['runtime']=dict(files=len(runtime),bytes=sum(int(x['size']) for x in runtime))
 info.update(trials=len(evidence),new_runs=len(comparison),max_abs=max(x['max_abs'] for x in comparison),strict_six=sum(x['physical_byte_matches']==6 for x in comparison),other_paths=sorted(set(files)-known),access_count=len(files),observed_foreign=0,python_socket_events=0,os_network_isolation=False)
 dump(dst/'summary.json',info);print(info)
if __name__=='__main__':review(*map(Path,sys.argv[1:]))
