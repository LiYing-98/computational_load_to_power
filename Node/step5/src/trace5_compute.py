"""Default: complete cache -> derived X tables. --core replays measured examples. --verify is offline."""
from trace5_series import *
from trace5_compare import compare
from trace5_kit import extract,q85

def perturb(runs):
 rows=[]
 # Deterministic display-rounding stress. Signs chosen relative to centered regressors,
 # not a random sample, uncertainty interval, calibration or refitting rule.
 for ident,t in runs.items():
  for lag in (-2,-t.cad,0,t.cad,2):
   bins=[t.compute(a,a+5,lag)for a in range(65,140,5)]
   for k in ('G','C'):
    x=np.array([r[k+'_W']for r in bins]);r=np.array([v['R_W']for v in bins])
    for bound in [0,.020,.065]:
     for sign in ([0]if bound==0 else[-1,1]):
      z=sign*np.sign(x-x.mean())
      noisy_x=x-z*(.01 if k=='G'else.005) if bound else x
      noisy_r=r+z*bound
      rows.append(dict(id=ident,shared_term=k,shift_s=lag,span_s=5,sign=sign,R_stress_W=bound,
        correlation=st.correlation(noisy_x,noisy_r),n_dependent=15,precision_verified=False))
 wr('round_stress',rows)

def verify():
 def load(name):return read('trace/'+name+'.csv')
 rows=load('windows');by={r['window_id']:r for r in rows}
 assert len(by)==len(rows)==25 and all(not yes(r['eligible_B'])and not yes(r['eligible_R'])for r in rows)
 assert len({x['deployment_id']for x in load('deployments')})==11
 assert all(x['source_id']in {y['source_id']for y in load('sources')}for x in rows)
 for w in rows:
  if w['source_id']==LAB:
   assert not any(w[k+'_W']for k in H)
   continue
  assert abs(float(w['G0_W'])+float(w['G1_W'])-float(w['G_W']))<1e-6
  assert abs(float(w['N_W'])-float(w['G_W'])-float(w['B_W']))<1e-6
  assert abs(float(w['B_W'])-float(w['C_W'])-float(w['R_W']))<1e-6
  assert not any(w[k]for k in ('valid_NG_s','valid_NGC_s','coverage_NG','coverage_NGC','B_NG_W','R_NGC_W'))
 for pair in load('pairs'):
  l,r=[by[pair[k+'_window']]for k in ('from','to')]
  assert l['run_id']==r['run_id'] and l['end_utc']<=r['start_utc']
  for k in H:
   x=k+'_W'
   assert abs(float(r[x])-float(l[x])-float(pair['delta'+x]))<1e-6
   if k in ('B','R'):assert abs(float(pair['delta'+x])+float(pair['cut'+x]))<1e-6
 raw=groups(load('intervals'),'mask_key')
 for row in load('segments'):
  seg=raw[(row['mask_key'],)]
  for a,b in zip(seg,seg[1:]):assert a['relative_end_s']==b['relative_start_s']
  for metric in ('NG','NGC'):
   assert abs(sum(float(v['duration_s'])for v in seg if yes(v[metric]))-float(row['valid_join_'+metric+'_s']))<1e-7
  for k in H:assert abs(float(row[k+'_Wh'])*3600-float(row[k+'_W'])*float(row['valid_join_NGC_s']))<1e-5
 for row in load('pdu'):
  bins=[r for r in load('pdu_5s')if r['id']==row['id']]
  assert abs(sum(float(v['PDU_W'])*float(v['valid_s'])for v in bins)/float(row['effective_s'])-float(row['PDU_W']))<1e-5
  assert int(row['rows'])==int(row['three_stream_points'])*3
  assert abs(sum(float(row[f'karman{i}_W'])for i in (1,2,3))-float(row['PDU_W']))<1e-7
 for p in load('predictions'):
  assert not set(p['train_keys'].split('|'))&set(p['sample_id'].split('__'))
  assert p['use_mode']=='X' and not yes(p['can_validate_node'])
  assert abs(float(p['predicted_W'])-float(p['observed_W'])-float(p['error_W']))<1e-6
  if p['route']=='split':assert abs(float(p['eC_W'])+float(p['eR_W'])-float(p['error_W']))<1e-6
 metrics=load('mixed_metrics')
 for key,g in groups(load('predictions'),'target','model_id').items():
  m=next(x for x in metrics if (x['target'],x['model'])==key)
  assert abs(st.mean(abs(float(x['error_W']))for x in g)-float(m['MAE_W']))<1e-7
 # Q85 on a ramp and on a point mass validates the graph interpolation convention.
 assert abs(q85(np.array([0,1]),np.array([0.,100.]))-85)<1e-8
 assert q85(np.array([0,1]),np.array([8.,8.]))==8
 kit=load('kit_vectors')
 assert len(kit)==13 and len([r for r in kit if r['issue']])==2
 for row in load('kit_shifts'):
  assert abs(float(row['chart_Q85_N_W'])-float(row['chart_Q85_G_W'])-float(row['chart_Q85_of_residual_W'])-float(row['chart_gap_minus_resid_Q85_W']))<1e-7
 assert {x['round']for x in load('search')}=={'1','2','3'}
 print('trace5: X-only. 25 windows, 21 contrasts, 4 PDU recordings, 11 KIT vector comparisons, mixed-run folds verified.')

def main():
 if '--verify'in sys.argv:return verify()
 if '--core'in sys.argv:
  for r in read('trace/inputs.csv'):
   if r['name'].startswith(('T_','K')):assert sha(T/r['name'])==r['sha256']
 else:initialize()
 deps,w,p,runs=team();add,kw=util();compare(w,runs);perturb(runs);extract()
 table('windows',w+kw);table('deployments',deps+add);table('pairs',p)
 verify()
if __name__=='__main__':main()
