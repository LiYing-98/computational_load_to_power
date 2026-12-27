"""Direct independent arithmetic on the released ZIP. No external data or project code used."""
from pathlib import Path
import hashlib,zipfile,io,csv,json
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if not __debug__:raise SystemExit('Use an interpreter with assertions enabled.')
from decimal import Decimal as D,getcontext
getcontext().prec=48
delivery=Path(__file__).resolve().parent
zip_path=delivery/read(''+str(delivery/'delivery.json'))['archive_name']
with zipfile.ZipFile(zip_path) as z:
 def tab(n):return list(csv.DictReader(io.StringIO(z.read('Training_step6_exp_1_revision/'+n).decode('utf-8-sig'))))
 def js(n):return json.loads(z.read('Training_step6_exp_1_revision/'+n))
 data=tab('tests/raw_windows.csv')
 current=tab('results/observations.csv')
 sds={r['run_id']for r in tab('tests/raw_jobs.csv') if r['state']=='COMPLETED' and int(r['hosts'])==1}
 assert len(sds)==5
 totals={};byjob={}
 for rid in sorted(sds):
  x=sorted([r for r in data if r['run_id']==rid],key=lambda t:int(t['i']))
  assert all(int(r['i'])==j for j,r in enumerate(x))
  assert len(x)==28 and all(int(r['valid_us'])>=855000000 for r in x[:27])and int(x[27]['valid_us'])<855000000
  pn=[(D(r['raw_G_W']),D(r['raw_C_proxy_W']),D(r['valid_us'])/10**6)for r in x]
  def w(v):return sum((g+c)*s for g,c,s in v)/sum(s for g,c,s in v)
  def collapse(v):return tuple(sum(a[i]*a[-1]for a in v)/sum(a[-1]for a in v) for i in (0,1))+(sum(a[-1]for a in v),)
  anchor=pn[:24]; hours=[collapse(anchor[i:i+4])for i in range(0,len(anchor),4)]
  g,c,s=collapse(anchor)
  byjob[rid]=[anchor,hours,pn,g,c]
  # Compare raw integration directly against archived mean data, without any study modules.
  for kind,ts in [('q',anchor),('h',hours)]:
   for i,r in enumerate(ts):
    ref,=[v for v in current if v['run_id']==rid and v['scale']==kind and int(v['i'])==i]
    assert ref['status']=='candidate' and r[2]==D(ref['s']) and abs(r[0]+r[1]-D(ref['K_W']))<D('1e-8')
 global_k=D('2711.1915450016313')
 for kind,idx in [('quarters',0),('hours',1)]:
  vs=[(job,t) for job,series in byjob.items()for t in series[idx]]
  ks=[g+c for _,(g,c,s)in vs]
  energy=sum((g+c+240)*s for _,(g,c,s)in vs)/3600000
  totals[kind]=dict(n=len(vs),seconds=sum(s for _,(g,c,s)in vs),conditional_kWh=energy,over=sum(k>2760 for k in ks),peak_W=max(ks)+240,
       MAE_W=sum(abs(k-global_k)for k in ks)/len(vs),MAPE_percent=sum(abs(1-global_k/k)for k in ks)*100/len(vs),under=sum(k>global_k for k in ks),
       over_after_C_average=sum(g+byjob[job][4]>2760 for job,(g,c,s)in vs),over_after_G_average=sum(c+byjob[job][3]>2760 for job,(g,c,s)in vs))
  assert abs(energy-D('88.10958131358441'))<D('1e-8')
 q,h=totals['quarters'],totals['hours']
 assert [q['over'],h['over'],q['over_after_C_average'],q['over_after_G_average'],q['under'],h['under']]==[51,0,51,0,58,10]
 assert q['seconds']==h['seconds']==D('107920.447123')
 assert sum(g+c>2760 for j,v in byjob.items()for g,c,s in v[2][:27])==63
 assert sum(g+c>2760 for j,v in byjob.items()for g,c,s in v[0][4:])==46
 bulk=sum((g+c)*s for j,v in byjob.items()for g,c,s in v[2])/3600000
 assert abs(bulk-D('92.868133097338'))<D('1e-8')
 # Check reported static totals from the separately stored laboratory points and Decimal interpolation.
 sample=tab('config/base_psu.csv')[0];gr=D(sample['G_dc_W']);cr=D(sample['C_proxy_dc_W'])
 for label in ('Delta','HPE'):
  power=D(0)
  for rail,units,out in ((12,1,cr+150),(54,2,gr/2)):
   src='H665' if label=='HPE'else 'D'+str(rail)
   curve=sorted((D(r['observed_dc_W'if label=='Delta'else 'declared_dc_W']),D(r['eff_pct'])) for r in tab('config/source_points.csv') if r['source']==src and int(r['rail_V'])==rail)
   (a,e),(b,f)=next((x,y)for x,y in zip(curve,curve[1:])if x[0]<=out<=y[0])
   power+=units*(out*100)/(e+(out-a)*(f-e)/(b-a))
  total=10*power
  assert abs(total-D('30193.014608'if label=='Delta'else '29830.714021'))<D('0.000001')
  totals[label]=dict(W=power,room_W=30000-total,max_hosts=int(30000//power),max_hosts_reserved=int(30000//(power+40)))
 v=dict(result='PASS',archive_sha256=sha(zip_path),method='zip members only. Independent weighted reduction of 140 raw windows and interpolation of the original point records without invoking study functions.',integrated_component_kWh=bulk,audit=totals)
 assert json.loads(json.dumps(v,default=str))==read(delivery/'direct_numeric.json')
 print('independent data in ZIP:',len(sds),q['over'],h['over'],round(q['conditional_kWh'],8),round(h['conditional_kWh'],8),round(bulk,8),totals['Delta']['max_hosts'],totals['HPE']['max_hosts'])
