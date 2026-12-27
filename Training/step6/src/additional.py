"""Inspect only locally held objects at the two checked remote HEADs."""
from base import *
import re
d=T/'step2/.runtime/node'
trees=[];logs=[]
for v,h in [('6.0','eabf23a07b2a0c60a289ff871dc3a46fff0d0421'),('6.1','d5458b9f8c3c4a767e6f2c894b008cb95200e6f7')]:
 a=git(d/('git_'+v),'ls-tree','-r',h).decode().splitlines()
 b=[r for r in a if '/results/' in r]
 rx=r'power(?!edge)|watts?|dcgm|nvml|rapl|ipmi|energy|pdu|telemetry|nvidia[-_]smi'
 hits=[r for r in b if re.search(rx,r,re.I)]
 print(v,len(a),len(b),len(hits),hits[:1])
 trees.append(dict(version=v,remote_head=h,day='2026-12-27',url='https://github.com/mlcommons/training_results_v'+v,files=len(a),result_files=len(b),path_regex=rx,matched=len(hits),matching_paths='|'.join(r.split('\t')[1] for r in hits)))
 for r in [r for r in b if v=='6.1' and 'TTA/results/' in r]:
  obj=r.split()[2];buf=(d/'obj'/obj).read_bytes()
  assert obj==hashlib.sha1(b'blob '+str(len(buf)).encode()+b'\0'+buf).hexdigest()
  t=buf.decode(errors='replace').lower()
  logs.append(dict(version=v,path=r.split('\t')[1],object=obj,sha256=sha(buf),power_events=t.count('power_reading'),pynvml=t.count('pynvml'),device_power_terms=len(re.findall(r'gpu[_ .-]*(power|watts)|power[._ -]*(draw|usage|gpu)|rapl|dcgm_fi_dev_power',t))))
table('audit/mlperf_tree.csv',trees)
table('audit/mlperf_logs.csv',logs)
print(len(logs),sum(x['power_events'] for x in logs),sum(x['device_power_terms'] for x in logs))
