from pathlib import Path
import sys,subprocess,platform,importlib.metadata as md
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common4 import *
def verify():
 trials={}
 for f in ('ledger','lookup'):
  a=read('tests/'+f+'_results.csv');assert all(yes(x['passed'])for x in a)and len(a)>=25
  trials[f]=len(a)
 assert len(json.loads((R/'examples/acceptance.json').read_bytes())['tests'])==25
 for f in read('checksums.csv'):assert sha(f['path'])==f['sha256']
 assert len(read('audit/upstream.csv'))==20 and len(read('audit/interface_upstream.csv'))==67
 assert not json.loads((R/'audit/history.json').read_bytes())['changes']
 k=json.loads((R/'kestrel/check.json').read_bytes());v=json.loads((R/'tests/independent.json').read_bytes())
 assert k['verified_energy_windows']==3640 and v['status']=='PASS'
 q=read('results/planning_answers.csv');assert len(q)==18 and {x['case_id']for x in q}=={x['case_id']for x in read('examples/planning_cases.csv')}
 assert not any(yes(x['accepted'])for x in q)
 assert [(x['case_id'],x['scenario_W'])for x in q if x['scenario_W']]==[('P04','128.2')]
 assert [float(x['reported_W'])for x in q if x['reported_W']]==[0,28]
 assert all(x['reason'] or x['CPU_after_W']for x in read('parameters/states.csv'))
 t=read('parameters/coverage.csv');s=read('evidence/search.csv');ids={x['search_id']for x in s}
 assert len(s)==len(ids)and all(r['search_ids']and set(r['search_ids'].split())<=ids for r in t)
 assert len(t)==728 and sum(yes(x['applicable'])for x in t)==659
 assert sum(int(r['n']) for r in read('parameters/pair_summary.csv'))==3755
 y=read('results/step5_interface.csv')
 assert not any(r['B_b_W']or r['R_b_W']for r in y)
 assert not any(r['N_b_W'] for r in y if r['reference_id']=='N09')
 assert [r['cpu_record_id']for r in y if yes(r['eligible_cpu'])]==['IJAVA_0']
 assert all(x['CPU_mean_W']==''for x in read('evidence/windows.csv')if x['window_id']!='IJAVA_0')
 assert all(float(x['low_W'])<0<float(x['high_W'])for x in read('validation/orfeo_changes.csv'))
 preds=read('validation/predictions.csv');assert len(set(x['prediction_id']for x in preds))==len(preds)
 figs=sorted((R/'figures').glob('*.png'))
 assert len(figs)==8
 assert len(read('figures/08_holdout.csv'))==990
 for f in figs:
  assert f.read_bytes()[:4]==b'\x89PNG'and read(f.with_suffix('.csv')) and f.with_suffix('.svg').stat().st_size>5000
 for f in ('templates/targets_v1','templates/hosts','templates/windows','templates/pairs','templates/sources','templates/socket_readings','templates/search','templates/predictions','templates/step5_interface'):
  tab=f.split('/')[-1];path={'predictions':'validation','targets_v1':'scope','step5_interface':'results'}.get(tab,'evidence')
  assert not set(header(tab))-read(path+'/'+tab+'.csv')[0].keys()
 u=read('results/scenarios_scale.csv')
 assert any(float(x['nodes'])==1000 and float(x['error_per_node_W'])==10 and abs(float(x['MWh'])-87.6)<1e-8 for x in u)
 data=dict(status='PASS',scope='计算、分层、接口和程序；未授予跨机预测或调节能力',tests=trials,including_kit=25,planning=len(q),targets=len(t),search_entries=len(s),evidence=v['integrity'],predictions=len(preds),scored=sum(yes(x['available'])for x in preds),interface=v['interface'],figures=len(figs),frozen_comparison='audit/history.json',independent='tests/independent.json')
 rev=json.loads((R/'revision/acceptance.json').read_bytes());assert rev['status']=='PASS' and rev['passed']=={'A':86,'B1':62,'B2':102}
 data['revision']=dict(passed=rev['passed'],extra_figures=rev['added_figures'],overview='revision/acceptance.json',calibration_holdouts=493,paired_holdouts=494,all_holdouts=495)
 save('reproducibility/acceptance.json',data);print(data)
 req={k:md.version(k)for k in ('numpy','pandas','pyarrow','pymupdf','matplotlib','mistune')}
 save('reproducibility/environment.json',dict(python=platform.python_version(),OS=platform.system(),libraries=req,rng='无抽样、无调参，按原始分组与预定规则划分，PYTHONHASHSEED=0，单线程BLAS',fonts='Microsoft YaHei'))
 save('reproducibility/requirements.txt',''.join(k+'=='+v+'\n' for k,v in req.items()))
if __name__=='__main__':verify()
