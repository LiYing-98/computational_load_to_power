"""Eligibility checks shared by review tests and the offline audit."""
import math
from collections import defaultdict
def union_seconds(periods):
 last=-math.inf;total=0
 for l,r in sorted(periods):
  if r<=l:raise ValueError('invalid clock')
  total+=max(0,r-max(l,last));last=max(last,r)
 return total
def ratio(num,den):return num/den if den>0 else None
def work(batches,dp,mask_counts=None):
 if any(len(b)!=dp for b in batches): raise ValueError('replicas')
 n=sum(map(sum,batches))
 if mask_counts is None:return n,None
 if len(mask_counts)!=n:raise ValueError('masks')
 return n,sum(mask_counts)
def counter(start,end,known_range=None):
 if end>=start:return end-start
 if known_range and 0<=end<start<known_range:return end+known_range-start
 return None
def window_energy(times,watts,limit):
 if len(times)!=len(watts)+1:raise ValueError
 s=e=0
 for a,b,w in zip(times,times[1:],watts):
  if b<=a:raise ValueError
  if b-a<=limit and math.isfinite(w):s+=b-a;e+=(b-a)*w
 return s,e/3600000
def component(n,g,c=None):
 # Each channel is (start, end, watts, verified_coverage, job/host identity, physical domain).
 if n is None or g is None:return None
 ch=[n,g]+([] if c is None else [c])
 if not all(m[3] for m in ch) or len({m[4] for m in ch})!=1:return None
 if [x[5] for x in ch]!=['N','G']+(['C'] if c is not None else []):return None
 secs=min(m[1] for m in ch)-max(m[0] for m in ch)
 if secs<=0:return None
 b=n[2]-g[2];r=b-c[2] if c is not None else None
 return secs,b,r
def unique_keys(rows):
 return set((r['family'],r['job'],r['attempt'],r['device'],r['hash']) for r in rows)
def audit_nlr(root):
 import csv
 def read(name):
  with open(root/name,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
 idx=read('sources/nlr_map.csv')
 assert len(unique_keys([dict(family='NLR',job=a['job_id'],attempt=a['attempt_id'],device=a['host_id']+a['channel'],hash=a['file_hash']) for a in idx]))==len(idx)
 assert not read('results/components.csv')
 jobs=read('nlr/jobs.csv')
 for r in jobs:
  sec=float(r['valid_s']);t=float(r['span_s']);p=float(r['G_group_W'])
  assert abs(ratio(sec,t)-float(r['coverage']))<1e-8
  assert abs(window_energy([0,sec],[p],t+1e-5)[1]-float(r['G_kWh']))<1e-7
  assert component(None,(0,t,p,True,r['run_id'],'G')) is None
  assert math.isclose(p,float(r['per_card_W'])*int(r['n'])*4,rel_tol=1e-8)
 for job in read('nlr/runs.csv'):
  if job['training_method']=='LoRA':
   assert work([[int(job['microbatch'])]*int(job['dp'])]*int(job['grad_accum']),int(job['dp']))==(int(job['global_batch']),None)
 return len(jobs)
