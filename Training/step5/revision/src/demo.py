"""Call the installed revision CLI for a small, explicit, cross-midnight LoRA scenario."""
from guard import B,O,P,sha,rows,table,save
import sys,json,subprocess,copy,math
def run():
 t0='2026-01-01T23:58:00+08:00'
 end='2026-01-02T00:13:00+08:00'
 base=dict(platform='Kestrel_EPYC9554x2_H100x4',start=t0,end=end,servers=[{'id':'H1'},{'id':'H2'}],periods=[
  dict(entity=m,task='L',state='running',business='LoRA',job_nodes=2,cards=[0,1,2,3],start_at=t0) for m in ('H1','H2')])
 def scenario(pid,model,biz='LoRA',anchor=True,platform=None,day2=False):
  a=copy.deepcopy(base);a.update(plan_id=pid,model=model)
  if day2:a['start']='2026-01-02T00:00:00+08:00'
  if platform:a['platform']=platform
  for c in a['periods']:
   if biz:c['business']=biz
   else:c.pop('business')
   if not anchor:c.pop('start_at')
  return dict(plan=a)
 req=[scenario('default','auto'),scenario('with_start','C3B300'),scenario('no_start','C3B300',anchor=False),
      scenario('no_business','auto',None,False),scenario('new_platform','C3B300',platform='B'),
      scenario('after_midnight','C3B300',day2=True),scenario('SD_default','auto','SD')]
 D=O/'examples'
 save(D/'lora.json',req[1]);save(D/'scenarios.json',req)
 cmd=[sys.executable,'-B',str(B/'src/planner.py'),str(D/'scenarios.json')]
 x=subprocess.run(cmd,cwd=B,text=True,encoding='utf8',capture_output=True,check=True)
 real=json.loads(x.stdout)
 save(D/'responses.json',real)
 vals={(a['model'],a['business'],a['parameter']):float(a['value']) for a in rows(P/'registry/candidates.csv')}
 def stage(h,s):return (h*vals['C3B300','LoRA','start300_W']+(s-h)*vals['C3B300','LoRA','body300_W'])/s
 expected=[vals['C1','LoRA','full_W'],stage(300,900),vals['C1','LoRA','full_W'],vals['C0','pooled','full_W'],None,stage(180,780),vals['C1','SD','full_W']]
 out=[]
 for i,(r,y) in enumerate(zip(real,expected,strict=True)):
  s=780 if i==5 else 900
  assert r['plan_id']==req[i]['plan']['plan_id']
  if y is None:assert r['status']=='unknown' and r['total_kWh'] is r['power_kW'] is None and r['unknown_node_h']==0.5
  else:
   assert r['status']=='ok' and abs(y*2/1000-r['power_kW'])<1e-12 and abs(y*2*s/3.6e6-r['total_kWh'])<1e-12
  out.append(dict(plan_id=r['plan_id'],seconds=s,response=r['status'],mean_W_per_server=y,mean_kW=r['power_kW'],total_kWh=r['total_kWh'],unknown_node_h=r['unknown_node_h'],methods='|'.join(sorted({a['method'] for a in r['balance']})),reasons='|'.join(sorted({a['reason'] for a in r['balance']})),status='PASS'))
 table(D/'summary.csv',out)
 save(D/'call.json',dict(cli='python -B src/planner.py examples/scenarios.json',planner_sha256=sha(B/'src/planner.py'),rc=x.returncode,stderr=x.stderr))
 print(len(real),'example calls checked against original candidate values')
if __name__=='__main__':run()
