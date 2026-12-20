"""Pure, conservative functions. W per powered node, J and monotone seconds. No fixture/data reads."""
from math import isfinite,isclose,fsum
from decimal import Decimal,InvalidOperation
import re
from unicodedata import normalize

_MISSING={'','?','-','--','—','…','nan','nat','nil','none','n/a','na','<na>','n.a.','null','unknown','unk','missing','unavailable','not known','not available','unverified','unidentified','unknown host','未知','未核','未核实','未披露','不详','无','缺失','未提供','不明','未确认','待核'}
def identity(x):
 """Return an identifiable key only. Numeric zero is a legal device index."""
 if type(x) not in (str,int) or (type(x)is int and x<0):return None
 s=normalize('NFKC',str(x)).strip()
 if s.casefold()in _MISSING or not s.isprintable():return None
 return s
def _channel_key(raw):
 """Normalize unsigned indices only. Named channels require an explicit crosswalk."""
 s=identity(raw)
 if s is None:return None
 if re.fullmatch(r'[0-9]+',s):return s.lstrip('0') or '0'
 if re.fullmatch(r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?',s):return None
 return s
def devices(ids,*,host_id=None,domain=None,topology=None):
 """Full CPU package coverage under a reviewed, host-specific alias map or None.

 The caller supplies the trusted inventory separately from channel measurements.
 Physical indices are unsigned integers. No inference from the spelling of a
 sensor name, or from how many channels were reported, is allowed.
 """
 if not isinstance(topology,dict) or topology.get('verified') is not True:return None
 host=identity(host_id)
 if not host or host!=identity(topology.get('host_id')):return None
 if domain!='package' or topology.get('domain')!=domain:return None
 inventory=topology.get('installed_ids');aliases=topology.get('aliases')
 if not isinstance(inventory,(list,tuple,range)) or not isinstance(aliases,dict):return None
 if not isinstance(ids,(list,tuple,range)) or not ids or len(ids)!=len(inventory):return None
 physical=set()
 for raw in inventory:
  slot=_channel_key(raw)
  if slot is None or not re.fullmatch(r'[0-9]+',slot) or slot in physical:return None
  physical.add(slot)
 mapping={}
 for alias,target in aliases.items():
  key=_channel_key(alias);slot=_channel_key(target)
  if key is None or slot not in physical or (key in mapping and mapping[key]!=slot):return None
  mapping[key]=slot
 found=set()
 for raw in ids:
  slot=mapping.get(_channel_key(raw))
  if slot is None or slot in found:return None
  found.add(slot)
 return found if found==physical else None
package_devices=devices
def _gpu_devices(ids):
 """Canonicalise physical indices before checking size or uniqueness."""
 if not isinstance(ids,(list,tuple,range)):return None
 names=set()
 for raw in ids:
  s=identity(raw)
  if not s:return None
  s=s.casefold()
  if re.fullmatch(r'[0-9]+',s):s=s.lstrip('0') or '0'
  elif re.fullmatch(r'[0-9+_.e-]+',s)and any(c.isdigit()for c in s):return None
  elif re.fullmatch(r'(?:socket|package|pkg|gpu|cpu)[ _:-]*[0-9]+',s):
   s=re.sub(r'([0-9]+)$',lambda m:m[0].lstrip('0') or '0',s)
  if s in names:return None
  names.add(s)
 return names or None
def number(x):
 if type(x)not in (str,int,float,Decimal) or x=='':raise ValueError('缺少数值')
 s=str(x).strip()
 if not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?',s):raise ValueError('非标准十进制数')
 try:q=Decimal(s)
 except (InvalidOperation,ValueError):raise ValueError('非数值')
 if not q.is_finite()or not isfinite(float(q))or (q and not float(q)):raise ValueError('数值越界')
 return q
def count(x,zero=False):
 q=number(x)
 if q!=int(q)or q<int(not zero)or q>10**10:raise ValueError('计数越界')
 return int(q)
def value(x):
 if x in (None,''):return None
 z=float(number(x))
 if z<0:raise ValueError('物理功率须非负')
 return z
def compatible(d,i,j):
 hosts=d.get('host_by_state',[d.get('host_id')]*3)
 if not isinstance(hosts,(list,tuple))or len(hosts)!=3:raise ValueError('三态主机映射')
 h=identity(hosts[i])
 if not h or h!=identity(hosts[j])or d.get('compatible%d%d'%(i,j))is not True:return False
 if 'host_by_state'in d and 'host_id'in d and h!=identity(d['host_id']):return False
 if any(d.get(f'S{k}_label')!=f'S{k}'for k in (i,j)):return False
 if i==1:
  dep=identity(d.get('deployment_1'))
  if not dep or dep!=identity(d.get('deployment_2')):return False
 return True
def states(d):
 powers=[value(d.get('C%d_W'%i)) for i in range(3)]
 quality=[d.get('S%d_label'%i)=='S%d'%i and d.get('complete%d'%i)is True and powers[i]!=None and powers[i]>0 for i in range(3)]
 res={}
 for i,j in [(0,1),(1,2),(0,2)]:
  ok=quality[i]and quality[j]and compatible(d,i,j)
  res[f'dC{i}{j}_W']=powers[j]-powers[i]if ok else None
 res.update(cut21_W=res['dC12_W'],cut20_W=res['dC02_W'])
 return res
def change(d):
 a,b=[value(d.get(k+'_W'))for k in ('before','after')]
 ok=d.get('same_host')is True and d.get('same_deployment')is True and d.get('valid_controls')is True and d.get('complete')is True and a and b
 return dict(dC22_W=b-a if ok else None,cut_W=a-b if ok else None,dC12_W=None)
def energy(d):
 n=count(d['installed']);ids=d.get('socket_ids',[]);vals=d.get('package_J',[])
 t=value(d.get('seconds'));common=value(d.get('common_seconds'))
 slots=package_devices(ids,host_id=d.get('host_id'),domain=d.get('domain'),topology=d.get('topology'))
 ok=t and common and math_close(t,common)and isinstance(vals,(list,tuple))and len(vals)==n==len(slots or ())
 ok=ok and d.get('verified_package')is True and d.get('unresolved_reset')is False and all(value(x)for x in vals)
 w=fsum(value(x)for x in vals)/common if ok else None
 return dict(cpu_W=w if w and isfinite(w)else None)
def math_close(a,b):return isclose(a,b,abs_tol=1e-6,rel_tol=1e-10)
def common_energy(series,installed,max_gap,wrap=None,*,host_id=None,domain=None,topology=None):
 """series keyed by channel, containing (s,cumulative J,flag of interval ending here).
 Intersect contiguous supported segments before prorating endpoints; never repair unmarked resets."""
 installed=count(installed)
 if not isinstance(series,dict):return None
 slots=package_devices(list(series),host_id=host_id,domain=domain,topology=topology)
 if not slots or len(slots)!=installed:return None
 max_gap=value(max_gap)
 if not max_gap:return None
 bounds=set();tracks=[]
 for sock,s in series.items():
  if not isinstance(s,(list,tuple))or any(not isinstance(t,(list,tuple))or len(t)!=3 for t in s):return None
  s=[(float(number(t)),value(v),flag) for t,v,flag in s]
  if len(s)<2 or any(b[0]<=a[0]for a,b in zip(s,s[1:])):return None
  rates=[]
  for (a,v,_),(b,w,flag) in zip(s,s[1:]):
   bounds.update((a,b))
   if flag not in ('valid','wrap_once') or b-a>max_gap or v is None or w is None:continue
   delta=w-v
   if flag=='wrap_once':
    limit=value(wrap.get(sock))if isinstance(wrap,dict)else None
    if delta>=0 or not limit or not 0<=w<v<limit:continue
    delta+=limit
   if delta>0 and isfinite(delta/(b-a)):rates.append((a,b,delta/(b-a)))
  tracks.append(rates)
 grid=sorted(bounds);jj=[0]*installed;joules=duration=0
 for a,b in zip(grid,grid[1:]):
  pw=[]
  for i,t in enumerate(tracks):
   while jj[i]<len(t)and t[jj[i]][1]<=a:jj[i]+=1
   if jj[i]<len(t)and t[jj[i]][0]<=a and t[jj[i]][1]>=b:pw.append(t[jj[i]][2])
  if len(pw)==installed:joules+=fsum(pw)*(b-a);duration+=b-a
 span=grid[-1]-grid[0]
 return dict(seconds=duration,dropped_s=span-duration,coverage=duration/span,cpu_W=joules/duration if duration and duration/span>=.95 and isfinite(joules/duration)else None)
def gpu_total(installed,per_card=None,total=None):
 ids=_gpu_devices(installed)
 if not ids or (per_card is not None and total is not None):raise ValueError('GPU覆盖重复或不明')
 if total is not None:return value(total)
 if not isinstance(per_card,dict)or ids!=_gpu_devices(list(per_card)):return None
 if any(value(t)is None for t in per_card.values()):return None
 return fsum(value(t)for t in per_card.values())
def account(d):
 r=states(d);points=[];contradiction=False
 g2=value(d.get('G2_W'))
 c2=value(d.get('C2_W'))if d.get('complete2') is True else None
 for i in (0,1):
  n=value(d.get(f'N{i}_W'));g=value(d.get(f'G{i}_W'));dc=r[f'dC{i}2_W']
  dr=d.get(f'dR{i}2_W');all_delta=d.get(f'dB{i}2_W')
  if all_delta is not None and dr is not None:raise ValueError('非卡总增量与分项重复')
  if d.get('add_abs_cpu')or d.get('dram_twice'):raise ValueError('重复基载或内存')
  delta=float(number(all_delta))if all_delta is not None else dc+float(number(dr))if dc!=None and dr!=None else None
  c=value(d.get(f'C{i}_W'))if d.get(f'complete{i}') is True else None
  b=n-g if n and g and d.get(f'anchor{i}_matched')is True and d.get('all_gpu')is True else None
  # CPU and the residual are parts of B. A negative remainder is a scope conflict,
  # not an unknown component that can be filled using a different state.
  if b is not None and (b<=0 or c is not None and b<c and not math_close(b,c)):
   b=None;contradiction=True
  r[f'B{i}_W']=b
  # A separately measured whole non-card increment does not require a CPU split.
  ok=b!=None and g2 and delta!=None and compatible(d,i,2)and d.get(f'boundary{i}2')is True
  if ok and (b+delta<=0 or c2 is not None and b+delta<c2 and not math_close(b+delta,c2)):
   ok=False;contradiction=True
  x=n+(g2-g)+delta if ok else None
  y=b+g2+delta if ok else None
  if ok:
   if not isfinite(x)or not isfinite(y)or not math_close(x,y)or y<=0:raise ValueError('节点功率不闭合')
   points.append(y)
  r.update({f'via_N{i}_W':x,f'via_B{i}_W':y})
 r['N2_W']=points[0]if points and not contradiction and all(math_close(t,points[0])for t in points)else None
 r['cross_anchor_gap_W']=points[1]-points[0]if len(points)==2 else None
 return r
def shared(d):
 ids=d['host_ids'];tasks=d['tasks']
 if not isinstance(ids,(list,tuple))or not isinstance(tasks,(list,tuple))or not ids:raise ValueError('任务清单缺损')
 ids=list(map(identity,ids));tasks=list(map(identity,tasks))
 if len(ids)!=len(tasks)or not all(ids+tasks)or len(set(zip(ids,tasks)))!=len(ids):raise ValueError('任务清单缺损或重复')
 supplied=d['base_by_host_W']
 bases={identity(k):v for k,v in supplied.items()}
 if None in bases or len(bases)!=len(supplied):raise ValueError('未知或重复主机')
 vals=[value(bases.get(k))for k in sorted(set(ids))]
 return dict(base_total_W=fsum(vals) if None not in vals else None,shared_assignments=len(ids)-len(vals),hosts=len(vals))
def scale(d):
 n=count(d['nodes'],True);w=float(number(d['bias_W']));h=value(d.get('hours'))
 return dict(bias_kW=w*n/1000,bias_MWh=w*n*h/1e6 if h!=None else None)
def guard(d):
 # Dependency ids share a namespace. A train parent can be a test baseline
 # or a test derivation even if their column labels differ.
 split=[]
 for side in ('train','test'):
  seen=set()
  for k in ('parent','baseline','window','derivation'):
   raw=d.get(side+'_'+k,[])
   if not isinstance(raw,(list,tuple,set)):return False
   for token in raw:
    v=identity(token)
    if not v:return False
    seen.add(v.casefold())
  split.append(seen)
 if split[0]&split[1]:return False
 if 'donor'in d:
  h=identity(d.get('test_host'));donor=identity(d['donor'])
  if not h or not donor or h.casefold()==donor.casefold():return False
 if 'mode'in d and d['mode']not in ('P','K','X'):return False
 if 'feature'in d and (not isinstance(d['feature'],str)or 'mode'not in d):return False
 if d.get('mode')=='P'and d.get('feature')not in {'model','cpu_model','installed','deployment','policy','sockets','planned_rate','tp','task','gpu_active','precision','planned_tokens','cap','batch_size','instances','engine'}:return False
 if 'request_W'in d and number(d['request_W'])!=number(d.get('record_W')):return False
 if 'nodes'in d:count(d['nodes'],True)
 return True
def fixture(kind,inputs):
 # The kit explicitly supplies these compatibility assumptions for synthetic cases only.
 d=dict(inputs)
 if kind in ('state','node','controls'):
  for i in range(3):
   d.setdefault('S%d_label'%i,'S%d'%i);d.setdefault('complete%d'%i,True)
  if 'host_by_state'not in d:d.setdefault('host_id','fixture')
  for i in (1,2):d.setdefault('deployment_'+str(i),'fixture')
  for k in ('compatible01','compatible02','compatible12','anchor0_matched','anchor1_matched','boundary02','boundary12','all_gpu'):d.setdefault(k,True)
  return account(d)if kind=='node'else states(d)
 if kind=='change':
  for k in ('same_host','same_deployment','valid_controls','complete'):d.setdefault(k,True)
  return change(d)
 if kind.startswith('energy'):
  # Only positional, unnamed synthetic kit channels have a fixture inventory.
  # Never infer a crosswalk for explicitly supplied channel labels.
  if 'socket_ids' not in d and 'topology' not in d:
   ids=list(range(len(d['package_J'])))
   d['socket_ids']=ids
   d.setdefault('host_id','fixture');d.setdefault('domain','package')
   d['topology']=dict(verified=True,host_id='fixture',domain='package',installed_ids=ids,aliases={i:i for i in ids})
  d.setdefault('common_seconds',d.get('seconds'))
  d.setdefault('unresolved_reset',False);d.setdefault('verified_package',True)
  return energy(d)
 if kind=='reject':
  try:
   if 'cpu_model'in d:
    import lookup
    return dict(accepted=any(r['accepted']for r in lookup.query(dict(d,mode='P',target='C0'))))
   return dict(accepted=guard(d))
  except ValueError:return dict(accepted=False)
 return {'scale':scale,'shared':shared}[kind](d)
