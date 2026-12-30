"""Exact 2.5 s power-cap intervention during a double shortage."""
from pathlib import Path
import sys,os,json,hashlib
from math import isclose
root=Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0,str(root/'src'))
from cooling21 import Config,initial,step
out=Path(sys.argv[1]);out.mkdir(parents=True)
spec=json.loads(Path('configs/C.json').read_text('utf-8-sig'))
spec['dx']['available_cooling_kW']=370
spec['fc']['Q_limit_kWth']=400
source={p.as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for folder in ['src','configs'] for p in Path(folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
assert source==json.loads(Path('runs/candidate2/summary.json').read_text('utf8'))['source']
log={'input':spec,'source':source}
for policy in ['fixed','capacity']:
 c=Config(spec,policy)
 s=initial(c,c.t0.isoformat(),24.,300.,'FC',True)
 def run(state,dt,cap):
  x={'start':state['start'],'site_id':c.site,'duration_s':dt,'boundary':'site_IT_AC_input','source':'half_step',
     'it_kW':706.665,'T_out_C':15.,'solar_W_m2':0.}
  a={'control_mode':'B','cap_kW':35.} if cap else {}
  y=step(json.loads(json.dumps(state)),x,a,dt,c)
  assert y['complete']
  return y
 a=run(s,2.5,False); checkpoint=a['next_state']
 assert checkpoint['phase_us']==2500000 and checkpoint['remaining_kW']==50 and a['Q_cool_kW']==400
 b=run(checkpoint,2.5,True)
 z=b['segments'][0]
 ti=24+300*2.5/30150
 dx=35*(132/285.15)*(ti-12+273.15)/(15+10-ti+12)
 fc=max(400-min(50,30*2.5),35*.55*1.2*1005*.65/700*(ti-15))
 assert z['both_short'] and z['trial_FC_kW']==fc==350 and z['mode']=='DX'
 assert abs(z['trial_DX_kW']-dx)<1e-6 and abs(z['Q_act_kW']-dx)<1e-6
 f=run(checkpoint,1.25,True); g=run(f['next_state'],1.25,True)
 assert b['next_state']==g['next_state'] and b['switches']==f['switches']==1 and not g['switches']
 assert abs(f['next_state']['remaining_kW']-(50-abs(dx-400)))<1e-6
 assert abs(f['E_cool_kWh']+g['E_cool_kWh']-b['E_cool_kWh'])<1e-6
 log[policy]=dict(expected_dx=dx,expected_fc=fc,delta=z['trial_DX_kW']-dx,initial=s,first=a,second=b,split=[f,g])
 print(policy,dx,z['trial_DX_kW']-dx,'OK')
log['ok']=True
(out/'trace.json').write_text(json.dumps(log,ensure_ascii=False,indent=2,allow_nan=False),'utf8')