"""R4, step A. Only locked inputs. No masks, scoring data or candidates."""
from guard import P,O,sha,rows,save,table
import json,collections,itertools
SCHEMES=('prior','prior_disjoint')
POLICIES=('C1','C3B300','LoRA_only')
def choose(policy,business):
 assert policy in POLICIES and business in ('LoRA','SD')
 return ('C3B300' if business=='LoRA' else 'C1') if policy=='LoRA_only' else policy
def packed(rr):
 # Original stamp precedes addition of host counts. Restore field types before hashing.
 data=[{k:int(v) if k in ('jobs','split_s','LoRA','SD') else float(v) if k=='value' else v
        for k,v in r.items() if k!='hosts'} for r in rr]
 return sha(json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode())
def main():
 lock=json.loads((P/'audit/forecast_lock.json').read_text(encoding='utf-8-sig'))
 assert len(lock['sha256'])==6
 for file,h in lock['sha256'].items():assert sha(P/file)==h,file
 F={(a['scheme'],a['fold'],a['run_id']):a for a in rows(P/'audit/folds.csv')}
 Q={a['run_id']:a for a in rows(P/'audit/requests.csv')}
 assert len(F)==368 and len(Q)==46
 rr=rows(P/'results/locked.csv')
 J={(r['scheme'],r['fold'],r['run_id'],r['method']):r for r in rr}
 assert len(J)==len(rr)==lock['requests']==4784
 assert set(J)=={(*f,m) for f in F for m in lock['methods']}
 A=collections.defaultdict(list)
 for r in rows(P/'registry/folds.csv'):A[r['params_id']].append(r)
 out=[]
 for (s,f,j),fold in sorted(F.items()):
  if s not in SCHEMES:continue
  q=Q[j];biz=q['business'];H=set(filter(None,fold['history'].split('|')))
  assert j not in H and len(H)==int(fold['n_history'])
  assert q['planned_cards_per_host']=='4' and q['start_anchor']=='conditional_zero'
  for p in POLICIES:
   m=choose(p,biz)
   z=J[s,f,j,m];pid=z['params_id'];x=z['executed_method']
   assert z['start_s']==q['origin_s']=='0' and z['end_s']==q['horizon_s']=='86400'
   assert len(H)==int(z['history_n'])
   par=A.get(pid,[])
   assert packed(par)==z['parameter_sha256'],pid
   if not pid:
    assert not H and z['branch']==x=='unknown' and not (z['run_W'] or z['head_W']) and z['native']==z['service']=='0'
   else:
    assert x in ('C1','C3B300','C0') and par and z['service']=='1'
    assert z['branch']==('direct' if x==m else 'fallback') and z['native']==str(int(m==x))
    used=H if x=='C0' else {i for i in H if Q[i]['business']==biz}
    for a in par:
     assert (a['scheme'],a['fold'],a['model'],a['jobs'],a['use_stage'])==(s,f,x,z['jobs'],'fold')
     assert a['business']==('pooled' if x=='C0' else biz) and a['platform']==q['platform'] and a['cpu_scope']==q['domain']
     assert set(a['used'].split('|'))==used and int(a['jobs'])==len(used)
    values={a['parameter']:a['value'] for a in par}
    if x=='C3B300':
     assert values=={'start300_W':z['head_W'],'body300_W':z['run_W']} and z['boundary_s']=='300'
    else:assert values=={'full_W':z['run_W']} and z['boundary_s']==z['head_W']==''
   out.append(dict(policy=p,business=biz,nodes=q['nodes'],**z))
 assert len(out)==276 and len({(r['scheme'],r['policy'],r['run_id']) for r in out})==276
 dest=O/'results/selection.csv'
 table(dest,out)
 info=dict(locked_rows=len(rr),inputs=lock['sha256'],selection_sha256=sha(dest),selected=len(out),branch_rule='whole job, LoRA_only = LoRA:C3B300 / SD:C1, exact method, unchanged original fallback',parameter_hashes_checked=len(out),script_sha256=sha(__import__('pathlib').Path(__file__)))
 save(O/'audit/selection_lock.json',info)
 print(len(rr),'locked, 6 digests and all selected fold values verified;',len(out),'choices',sha(dest))
if __name__=='__main__':main()
