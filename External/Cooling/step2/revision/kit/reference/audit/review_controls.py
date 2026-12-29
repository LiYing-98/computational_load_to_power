"""Cooling Step2 v2.0.0 supplemental probes. Usage: python3 -B review_controls.py /path/to/External/Cooling/step2
Only reads the specified source. Use --annual to invoke run.annual on a fresh synthetic year in a temporary folder.
"""
from pathlib import Path
import sys, tempfile, argparse, csv, json
from datetime import timedelta
from copy import deepcopy
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('step2',type=Path)
p.add_argument('--annual',action='store_true')
args=p.parse_args()
sys.path.insert(0,str(args.step2.resolve()))
from cooling2 import Config, step, initial, totals
from bridge import batch
from run import read, annual
cfg=read(args.step2/'data/year_2026_01/annual_case.json')
c=Config(cfg)
def driver(t=0,d=5,it=500,to=35,**kw):
 return dict(start=(c.t0+timedelta(seconds=t)).isoformat(),duration_s=d,site_id=c.site,boundary='site_IT_AC_input',it_kW=it,T_out_C=to,solar_W_m2=0,source='test',**kw)
def run(m,x,st=None,a=None):
 return step(st,x,a or {},x['duration_s'],m)
def short(r):
 return {k:r[k] for k in ('complete','P_cool_kW','Q_cool_kW','T1_C','mode_end','switches','reason','valid_s','first_out_s')}

out={}
site=dict(site_id=c.site,timezone=c.offset,formal=False)
it=dict(driver(),evidence='test')
x=driver(available_kW=0)
row,st=next(batch(site,[x],[it],c,driver(t=5)['start']))
rowact,_=next(batch(site,[driver()],[it],c,driver(t=5)['start'],actions=[dict(start=x['start'],duration_s=5,available_kW=0)]))
out['available_0_kW']={'direct':short(run(c,x)),'weather_field':short(row),'action_field':short(rowact)}
for dt in (5,900):
 z=deepcopy(cfg)
 z['control'].update(dt_s=dt,initial_C=25.5)
 try:
  out[f'control_{dt}s']=short(run(Config(z),driver(d=900)))
 except ValueError as e:
  out[f'control_{dt}s']={'rejected':str(e)}
z=deepcopy(cfg)
z['dx']['available_cooling_kW']=600
m=Config(z)
r=run(m,driver(d=3600,it=620))
qtrs=[]
st=None
for j in range(4):
 y=run(m,driver(t=900*j,d=900,it=620),st)
 st=y['next_state']
 qtrs.append(y)
out['first_out_s']={'direct':r['first_out_s'],'quarters':[q['first_out_s'] for q in qtrs],'concatenated_local_times':totals([a for q in qtrs for a in q['segments']],3600)['first_out_s']}
if args.annual:
 from contextlib import redirect_stdout
 from io import StringIO
 data=[driver(t=i*3600,d=3600,it=500 if i<8759 else 620) for i in range(8760)]
 with tempfile.TemporaryDirectory() as d:
  root=Path(d)/'out'
  with redirect_stdout(StringIO()):
   annual(m,data,root)
  with (root/'hourly.csv').open(encoding='utf8') as f:
   last=None
   for item in csv.DictReader(f):last=item
  out['first_out_s'].update(last_hour_csv_s=float(last['first_out_s']),summary_relative_to_last_hour_s=read(root/'summary.json')['first_out_s']-8759*3600)
print(json.dumps(out,indent=2,ensure_ascii=False))
