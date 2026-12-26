"""Small guard example, separate from the model scores."""
import sys,csv,math,json
from pathlib import Path
S=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(S/'src'))
from whole_window import correct_once
def rows(name):
 with (S/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
v={r['parameter']:float(r['value']) for r in rows('registry/parameters.csv') if r['registry_id']=='S01_LoRA_16_headless'}
base=dict(body_W=v['base_W'],loss_Wh=v['loss_Wh'],window_s=900,covered_s=900,contains_whole_start=True)
w,k=correct_once(**base)
expected=(v['base_W']*(900-v['start_s'])+(v['base_W']-3600*v['loss_Wh']/v['start_s'])*v['start_s'])/900
assert math.isclose(w,expected,abs_tol=1e-8) and abs(w*.25/1000-k)<1e-10
def rejected(**kw):
 try:correct_once(**(base|kw))
 except ValueError:return True
 return False
assert rejected(already_applied=True) and rejected(contains_whole_start=False) and rejected(loss_Wh=1000)
t=[r for r in rows('results/fit/prior_windows.csv') if r['method']=='C2' and float(r['start_s'])==0]
assert len(t)==22 and all(rejected(covered_s=float(r['valid_s'])) for r in t)
print(json.dumps(dict(scope='one complete planned quarter, per card, S01_LoRA_16_headless',only_e_W=w,integrated_W=expected,kWh=k,rejected_incomplete_historical_first_quarters=len(t),double_count_crossing_and_negative_rejected=True),indent=2))
