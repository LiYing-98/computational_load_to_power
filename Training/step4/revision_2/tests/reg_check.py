"""Independent checks on second-revision outputs. No planning implementation imported."""
import argparse,csv,json,math,collections
from decimal import Decimal as D, getcontext
from pathlib import Path
from datetime import datetime,timezone,timedelta

getcontext().prec=40
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def load(p):return json.loads(p.read_bytes())
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def save(p,rows):
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def num(x):return D(str(x))
def blank(x):return x is None or x==''
def check(group,key,metric,want,got,unit,path):
    tol={'W':D('1e-5'),'s':D('1e-6'),'kWh':D('1e-9'),'card_h':D('1e-9')}.get(unit,D(0))
    diff=None
    if blank(want) or blank(got):
        ok=blank(want)==blank(got)
    elif unit=='exact':
        ok=str(want)==str(got)
    else:
        diff=num(got)-num(want)
        ok=diff.is_finite() and abs(diff)<=tol
    tests.append(dict(check_id=f'RI{len(tests)+1:04d}',scope=group,object=key,metric=metric,unit=unit,
                      baseline=want,actual=got,atol=tol,delta=diff,status='PASS' if ok else 'FAIL',evidence='results/reg/'+path))

def startup(p,n,t):
    """W times seconds from one entry. Use the original registry's decimals."""
    base=p['base_W'];d=p['start_s'];e=p['loss_Wh']
    return n*(base*num(t)-(D(3600)*e*min(num(t)/d,1) if d else 0))

def cases(R,S):
    a=load(R/'fixtures/fixture_inputs.json')
    result=load(R/'fixtures/fixture_actual.json')
    for k,z in a.items():
        if not k.startswith('G'):continue
        for i,pair in enumerate(z['two_groups_W']):
            known=[n for n in pair if n is not None]
            q=result[k]
            for f,want in [('known_W',sum(known) if known else None),('total_W',sum(known) if len(known)==len(pair) else None)]:
                check('zero_unknown',k+'|'+str(i),f,want,q[f][i],'W','fixtures/fixture_actual.json')
    l=lib['S01_LoRA_16_headless']
    for row in read(R/'continuation.csv'):
        key=row['mode']
        x,y=(0,60) if key=='part1' else (60,960)
        work=startup(l,16,y)-startup(l,16,x)
        for f,v,u in [('mean_W',work/(y-x),'W'),('energy_kWh',work/3600000,'kWh'),('running_card_h',D((y-x)*16)/3600,'card_h')]:
            check('midnight',key,f,v,row[f],u,'continuation.csv')
    check('midnight','part1','remaining_s',l['start_s']-60,load(R/'part1.json')['live'][0]['start_remaining_s'],'s','part1.json')
    aligned=read(R/'aligned_windows.csv')
    for clock,d in [('calendar',600),('relative',900)]:
        q=next(z for z in aligned if z['clock']==clock and z['scale_s']=='900' and num(z['shift_s'])==0 and num(z['min_coverage'])==num('.95') and not num(z['start_s']))
        work=startup(l,16,d)
        for f,v,u in [('width_s',d,'s'),('predicted_W',work/d,'W'),('predicted_kWh',work/3600000,'kWh'),('identity','unverified','exact')]:
            check('offgrid',clock,f,v,q[f],u,'aligned_windows.csv')
    reserve=load(S/'plans/reserve.json')
    m=[z for z in read(R/'reserve.csv') if z['scale_s']=='60']
    active=[g for g in reserve['groups'] if g['mode']=='enter']
    maxima=[];mask=0;levels=[]
    for i,r in enumerate(m):
        x=i*60;y=x+60
        bids=[g for g in active if g['start_s']<=x<g.get('end_s',reserve['duration_s'])]
        assert num(r['start_s'])==x and num(r['end_s'])==y
        if not bids:
            mask+=1;levels.append(None);assert not r['revised_input_W'] and not r['total_kWh']
            continue
        assert len(bids)==1
        g=bids[0];v=x-g['start_s'];n=len(g['cards'])
        ex=(startup(l,n,v+60)-startup(l,n,v))/60
        maxima.append(abs(num(r['revised_input_W'])-ex));levels.append(ex)
    dif=[abs(x-y) for x,y in zip(levels,levels[1:]) if x is not None and y is not None]
    check('reserve','60s','max_abs_window_gap',0,max(maxima),'W','reserve.csv')
    check('reserve','60s','unknown_count',mask,sum(z['exclusion']=='unknown_all' for z in m),'exact','reserve.csv')
    check('reserve','60s','adjacent_pairs',len(dif),sum(bool(z['revised_delta_W']) for z in m),'exact','reserve.csv')
    check('reserve','60s','max_change',max(dif),max(num(z['revised_delta_W']) for z in m if z['revised_delta_W']),'W','reserve.csv')
    check('reserve','60s','known_energy',sum(x for x in levels if x is not None)/60000,sum(num(z['known_kWh']) for z in m if z['known_kWh']),'kWh','reserve.csv')

def catalog(R,S):
    rows=read(R/'catalog.csv')
    for z in rows:
        k=z['model_id'];p=load(S/('revision/plans/catalog/'+k+'.json'))
        g=p['groups'][0];n=len(g['cards']);rid=g['registry_id']
        for f in ['tier','business','registry_id']:
            check('catalog',k,f,g.get(f,''),z[f],'exact','catalog.csv')
        if rid not in lib:
            check('catalog',k,'unknown_card_h',n,z['unknown_card_h'],'card_h','catalog.csv')
            check('catalog',k,'reason','unavailable_registry',z['reason'],'exact','catalog.csv')
            assert all(not z[x] for x in ('group_kWh','first_W','hour_kWh','group_W','first_kWh'))
            continue
        q=lib[rid]
        for d,f in [(900,'first_kWh'),(3600,'hour_kWh')]:
            area=q['base_W']*n*d
            if g['mode']=='enter':area=startup(q,n,d)
            if 'stage_at_s' in q:
                assert g['phase_s']==0 and g['age_s']==0
                visible=max(0,min(d-q['stage_at_s'],q['stage_length_s']))
                period=q['high_s']+q['low_s']
                high=(visible//period)*q['high_s']+min(visible%period,q['high_s'])
                area+=n*(high*q['high_W']+(visible-high)*q['low_W']-visible*q['base_W'])
            check('catalog',k,f,area/3600000,z[f],'kWh','catalog.csv')
            name='first_W' if d==900 else 'group_W'
            check('catalog',k,name,area/d,z[name],'W','catalog.csv')

def calendar(R,S):
    base={(z['scenario'],z['seed']):z for z in read(R/'pool.csv')}
    assert len(base)==98
    annual=read(R/'annual.csv');drift=[]
    for rec in read(R/'schedules.csv'):
        k=rec['scenario'];p=load(S/rec['plan']);pool=base[k,rec['seed']]
        case='|'.join([rec['plan_id'],k,rec['seed'],p['origin']])
        def expected(lo,hi,energy=False):
            run=allocated=unknown=reserve=0
            wh=D(0)
            for g in p['groups']:
                seconds=max(0,min(hi,g.get('end_s',p['duration_s']))-max(lo,g['start_s']))
                card_s=len(g['cards'])*num(seconds)
                allocated+=card_s
                if g['mode']=='reserved':
                    reserve+=card_s;continue
                run+=card_s
                rid=g.get('registry_id','')
                if rid not in lib:unknown+=card_s
                elif energy:
                    assert g['mode'] in ('ongoing','proxy') and rid.endswith('_full')
                    wh+=card_s*lib[rid]['base_W']
            installed=p['installed']*num(hi-lo)
            other=installed-allocated
            assert p.get('other_W_card') is None and p.get('allocated_idle_W_card') is None
            return dict(installed_card_h=installed/3600,running_card_h=run/3600,allocated_card_h=allocated/3600,
                active_unknown_h=unknown/3600,allocated_idle_unknown_h=reserve/3600,other_unknown_h=other/3600,
                unknown_card_h=(unknown+reserve+other)/3600,known_kWh=wh/3600000)
        e=expected(0,p['duration_s'])
        for f,v in e.items():
            if f!='known_kWh':check('schedules',case,f,v,pool[f],'card_h','pool.csv')
        if k not in ('B0_365d','B1_365d'):continue
        epoch=datetime.fromisoformat(p['origin'])
        for z in annual:
            if z['scenario']!=k:continue
            label=z['calendar'];step=int(z['scale_s'])
            if len(label)==4:
                lo=0;hi=p['duration_s']
            else:
                month=int(label[-2:])
                start=epoch.replace(month=month)
                end=(start+timedelta(days=32)).replace(day=1)
                lo=int((start-epoch).total_seconds());hi=int((end-epoch).total_seconds())
            ref=expected(lo,hi,True);key='|'.join([k,label,str(step)])
            for f in ('installed_card_h','running_card_h','allocated_card_h','active_unknown_h','other_unknown_h','unknown_card_h','known_kWh'):
                check('annual',key,f,ref[f],z[f],'kWh' if f=='known_kWh' else 'card_h','annual.csv')
            check('annual',key,'windows',(hi-lo)//step,z['windows'],'exact','annual.csv')
            check('annual',key,'total_kWh',None,z['total_kWh'],'kWh','annual.csv')
            if len(label)==4 and step==900:
                old=next(t for t in read(S/'revision/results/r01/pool.csv') if t['scenario']==k)
                assert old['known_kWh']==pool['known_kWh']
                drift.append(dict(scenario=k,decimal_calendar_kWh=ref['known_kWh'],annual_900_kWh=z['known_kWh'],
                    annual_minus_decimal_kWh=num(z['known_kWh'])-ref['known_kWh'],old_scale0_kWh=old['known_kWh'],new_scale0_kWh=pool['known_kWh'],
                    new_minus_old_scale0_kWh=num(pool['known_kWh'])-num(old['known_kWh']),
                    scale0_minus_decimal_kWh=num(pool['known_kWh'])-ref['known_kWh'],
                    use='Floating cumulative endpoint diagnostic only. Annual table assessed at 900 and 3600 s.'))
    save(R/'scale0_roundoff.csv',drift)

if __name__=='__main__':
    P=argparse.ArgumentParser();P.add_argument('--repo',type=Path,required=True);P.add_argument('--out',type=Path,required=True)
    a=P.parse_args();S=a.repo.resolve()/'Training/step4';o=a.out.resolve();R=o/'results/reg';A=o/'audit';tests=[]
    lib=collections.defaultdict(dict)
    for r in read(S/'revision/registry/parameters.csv'):lib[r['registry_id']][r['parameter']]=num(r['value'])
    cases(R,S);catalog(R,S);calendar(R,S)
    archived=read(o/'results/regression.csv')
    assert len(set(z['check_id'] for z in archived))==len(archived) and all(z['status']=='PASS' for z in archived)
    save(A/'reg_independent.csv',tests)
    bad=[r for r in tests if r['status']!='PASS']
    summary=dict(status='FAIL' if bad else 'PASS',historical_fixture_sets=7,catalog_plans=47,original_schedule_seeds=98,
           archive_fields=len(archived),independent_fields=len(tests),independent_failures=len(bad),
           archive_scopes=collections.Counter(z['scope'] for z in archived),independent_scopes=collections.Counter(z['scope'] for z in tests))
    dump(A/'reg_summary.json',summary);print(summary)
    if bad:print(bad[:4]);raise AssertionError('Independent regression discrepancy')
