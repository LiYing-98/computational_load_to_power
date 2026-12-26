"""Cross-check both archived and corrected replies. No expected labels supplied to either entry."""
from pathlib import Path
import argparse,csv,json,math,subprocess,sys,statistics
from itertools import permutations
from fractions import Fraction
from decimal import Decimal as D
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from baseline import put,dump,read,digest,ROOT
def load(p):return json.loads(p.read_bytes())
def same(x,y,tol):assert abs(float(x)-float(y))<=tol,(x,y)
def verify(repo,out,k):
 a=out/'audit';b=out/'results';ref=repo/'Training/step4/revision'
 inputs=load(a/'inputs.json');actual=load(a/'ib_actual.json')|load(a/'m_actual.json')
 assert set(actual)==set(inputs) and len(actual)==44
 dump(a/'actual.json',dict(sorted(actual.items())))
 run=subprocess.run([sys.executable,'-B','examples/check_cases.py','--actual',str(a/'actual.json')],cwd=k,capture_output=True)
 (a/'case_verdict.json').write_bytes(run.stdout)
 assert run.returncode==0 and json.loads(run.stdout)['fields_match'],run.stdout
 cases=read(a/'m_cases.csv')+read(a/'ib_cases.csv')
 assert len(cases)==80 and len({(z['family'],z['case_id'],z['clock'],z['version']) for z in cases})==80
 assert all((out/z['evidence']).is_file() and (z['verdict']=='PASS' if z['version']=='corrected' else z['verdict']=='REPRODUCED') for z in cases)
 put(b/'cases.csv',cases)
 from m import select
 totals=[]
 for key,z in inputs.items():
  if not key.startswith('M'):continue
  n=0
  for perm in permutations(z['candidates']):
   chk=select(list(perm));n+=1
   assert chk==actual[key]
   if not perm:continue
   v={x['run_id']:Fraction(x['level_W4']) for x in perm}
   mid=statistics.median(v.values());d=min(abs(x-mid) for x in v.values())
   assert mid==Fraction(chk['median_W4']) and d==Fraction(chk['min_distance_W4'])
   assert chk['tied_ids']==sorted(y for y in v if abs(v[y]-mid)==d)
  totals.append(dict(case_id=key,permutations=n,status='PASS',representative=actual[key]['representative']))
 put(a/'median_permutations.csv',totals)
 # Alternative physical check uses explicit enumeration only for the supplied, small cases.
 P=read(ref/'registry/parameters.csv')
 def independent_ids(ob):
  if 'card_ids' not in ob:return None
  result=[]
  for term in ob['card_ids'].split(','):
   ends=list(map(int,term.split('-')))
   if ends[0]>ends[-1]:return False
   result.extend(range(ends[0],ends[-1]+1))
  if len(result)!=len(set(result)):return False
  return sorted(result)
 detail=[]
 for version in ('frozen','corrected'):
  current=load(a/('ib_frozen.json' if version=='frozen' else 'ib_actual.json'))
  for key,z in inputs.items():
   if key.startswith('M'):continue
   p=b/'ib'/version/key;receipt=load(p/'receipt.json');cli=receipt['cli'];decision=current[key]
   assert decision==receipt['function']==receipt['cli_extracted']
   assert receipt['version']==version and receipt['registry_sha256']==digest(repo/z['registry'])
   entry='plan_evaluate.py' if key.startswith('I') else 'plan_generate.py'
   assert digest((ref if version=='frozen' else ROOT)/'src'/entry)==cli['entry_sha256']
   emitted={f.name:digest(f) for f in (p/'cli').glob('*') if f.is_file()}
   assert cli['files']==emitted
   if decision['status']=='reject':
    assert cli['exit']==2 and not emitted and not (p/'function.json').exists() and cli['stderr'].strip()=='REJECT '+decision['reason']
   else:assert cli['exit']==0 and emitted
   j=load(repo/z['catalog']/z['plan']);g=j['groups'][0]
   if key.startswith('I'):
    obs=z['observations'];expected='verified'
    for x in obs:
     numbers=independent_ids(x)
     if numbers==False or (numbers is not None and numbers!=sorted(g['cards'])) or ('cards' in x and int(x['cards'])!=len(g['cards'])):expected='reject';break
     if numbers is None:expected='count_only' if x.get('cards') else 'unverified'
    if version=='frozen':expected='not_checked'
    if expected=='reject':assert decision['status']=='reject' and 'group=g' in decision['reason'] and 'row=' in decision['reason']
    else:
     assert decision['identity']==expected and decision['n']==4 and decision['valid_s']==3600
     prm={r['parameter']:D(r['value']) for r in P if r['registry_id']==g['registry_id']}
     assert all(x['left_W']==x['right_W']==500 for x in obs)
     expected_W=D(len(g['cards']))*(prm['base_W']-prm['loss_Wh'])-500
     same(decision['MAE_W'],expected_W,1e-5)
     lines=[u for u in read(p/'cli/windows.csv') if float(u['origin_s'])==0 and float(u['min_coverage'])==.95 and u['scale_s']=='900']
     assert len(lines)==4 and all(u['eligible']=='True' for u in lines)
     for h,u in enumerate(lines):
      val=D(len(g['cards']))*(prm['base_W']-(prm['loss_Wh']*4 if h==0 else 0))
      same(u['predicted_W'],val,1e-5);same(u['predicted_kWh'],val/4000,1e-9)
   else:
    g.update(z['set'])
    for col in z['drop']:g.pop(col,None)
    prm=[r for r in P if r['registry_id']==g['registry_id'] and r['parameter']=='base_W']
    expect_reject=version=='corrected' and g['tier']=='B0' and bool(g.get('business','').strip())
    expected='reject' if expect_reject else 'known' if prm else 'unknown'
    assert decision['status']==expected
    if expected=='known':
     val=D(prm[0]['value'])*len(g['cards']);same(decision['group_W'],val,1e-5);same(decision['group_kWh'],val/1000,1e-9)
     assert decision['registry_id']==g['registry_id'] and decision['tier']==g['tier'] and decision['business']==prm[0]['business']
    elif expected=='unknown':
     assert decision['group_W'] is None and decision['group_kWh'] is None
     same(decision['unknown_card_h'],len(g['cards']),1e-9)
    else:assert 'business_conflict' in decision['reason']
   assert j==load(p/'plan.json')
   detail.append(dict(key=key,version=version,independent_expected=expected,actual=decision['status'],file_count=len(emitted),invocation_exit=cli['exit'],evidence=(p/'receipt.json').relative_to(out).as_posix(),verdict='PASS'))
 put(a/'independent_ib.csv',detail)
 extra=read(a/'ib_extra.csv')
 for z in extra:
  assert z['result']=='PASS'
  p=out/z['evidence'];r=load(p)
  if z['status']=='reject':assert not r['cli']['files'] and not any((p.parent/'cli').glob('*')) and not (p.parent/'function.json').exists()
 print('PASS new 44, archived/revised IB receipts',len(detail),'additional',len(extra),'M permutations incl empty',sum(i['permutations'] for i in totals))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
 repo=args.repo.resolve()
 verify(repo,args.out.resolve(),repo.parent/'.runtime/Training_step4_revision_2_kit_ceb81968')
