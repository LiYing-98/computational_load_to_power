"""C2, C3. Track each service independently and expose the spatial boundary."""
from math import fsum
from copy import deepcopy
from .io1 import load,lines,write,csvrows,digest,project,E
from .engine import solve
from .clock1 import interval
from .build import bind
SERVICES='ABCD'

def bound():
    layout=load(E/'layout.json'); demand=csvrows(E/'demand.csv')
    qs=bind(layout,demand)+bind(layout,demand,series='ref',reference=True)
    assert qs==lines(E/'day.jsonl')
    dynamic=bind(load(E/'states.json'),csvrows(E/'switch.csv'),True,'transition')
    for u,v in zip(dynamic,lines(E/'transitions.jsonl'),strict=True):
        assert dict(u,case_id=v['case_id'])==v
    return qs+lines(E/'transitions.jsonl')+lines(E/'gap.jsonl')

def sites(q,x):
    for d in [x]+x['details']:
        top=d is x
        base=dict(scenario_id=q['case_id'],series=q['series'],slot=q['slot'],start=q['start'],
            timezone=q['start'][-6:],duration_s=q['duration_s'],spatial_level='site' if top else 'rack_group',
            scope_id='planning_site' if top else d['id'],rack_group=None if top else d['rack_group'],
            rack_id=None,cooling='unspecified',boundary=q['boundary'])
        for k in ('hosts','packages','cards','run_cards','bare_cards','resident_cards','inactive_cards'):base[k]=d[k]
        for k in ('run','idle','G','C','R','B','bare','resident','inactive'):
            w=d[k+'_W'];base[k+'_kW']=None if w is None else w/1000
        ok=d['server_kW'] is not None
        yield dict(**base,other_whole_host_kW=None,server_kW=d['server_kW'],shared_kW=None,it_kW=None,
            scope_coverage='complete' if ok else 'partial',time_coverage=1 if ok else 0,server_status=x['status'],
            it_status='missing_shared',included_losses='假设机内风扇、机内电源损耗、内存及机内网卡已含于R',
            excluded_items='机柜共享电源与损耗、外置交换及存储、外部液冷辅助、UPS及其余设施均未计入',
            source_id='examples/'+dict(day='day',ref='day',gap='gap',transition='transitions')[q['series']]+'.jsonl#'+q['case_id'],
            formal=False,missing_reason=(x['reason']+' ' if not ok else '')+'机外IT总量、实际柜号、冷却类别未知；分区行不可与场站行相加')

def contributions(q,x):
    groups={}
    for s in SERVICES:
        a=[u for u in x['calls'] if u['service']==s]
        assert len({(u['ref_id'],u['rho'],u['k'],u['reference_W']) for u in a})==1
        m=sum(u['n'] for u in a);z=a[0];ref=m*z['reference_W'];g=m*z['G_group_W']
        groups[s]=dict(case_id=q['case_id'],series=q['series'],slot=q['slot'],start=q['start'],service=s,
            ref_id=z['ref_id'],instances=m,run_cards=m*z['gpu_count'],rho=z['rho'],k=z['k'],
            ref_W=ref,run_W=g,linear_W=ref*z['rho'],delta_vs_reference_W=ref*(z['k']-1))
    assert abs(fsum(v['run_W'] for v in groups.values())-x['run_W'])<=1e-6
    return groups

def compare(q,x,parts,out,baseline):
    row=project(q,x)
    m={k:fsum(v[k] for v in parts.values())for k in ('ref_W','linear_W','delta_vs_reference_W')}
    fixed=x['idle_W']+x['B_W'];above=m['delta_vs_reference_W']>1e-6
    for k in ['hold','linear']:
        run=m['ref_W' if k=='hold' else 'linear_W'];p=(run+fixed)/1000;e=p*q['duration_s']/3600
        baseline.append(dict(row,case_id=k+'_'+str(q['slot']),series=k,run_W=run,G_W=run+x['idle_W'],
            server_kW=p,server_kWh=e,mode='contrast_'+k))
    h,l=baseline[-2:]
    assert abs(x['server_kW']-h['server_kW']-m['delta_vs_reference_W']/1000)<1e-6
    out.append(dict(case_id=q['case_id'],slot=q['slot'],start=q['start'],duration_s=q['duration_s'],
        day_kW=x['server_kW'],hold_kW=h['server_kW'],linear_kW=l['server_kW'],
        day_minus_hold_kW=x['server_kW']-h['server_kW'],day_minus_linear_kW=x['server_kW']-l['server_kW'],
        day_minus_hold_kWh=x['server_kWh']-h['server_kWh'],day_minus_linear_kWh=x['server_kWh']-l['server_kWh'],
        above_reference=above,**{s+'_delta_W':v['delta_vs_reference_W'] for s,v in parts.items()}))

def shared(q,x,grid,rows):
    for label,value in [('unknown',None),('zero',0),('site_assumption',12000),('network_only',None)]:
        t=dict(q,shared_W=value);y=solve(t,grid)
        assert y['server_kW']==x['server_kW']
        if value is None:assert y['it_kW'] is None and y['it_kWh'] is None
        else:assert abs(y['it_kW']-x['server_kW']-value/1000)<1e-6
        rows.append(dict(case_id=q['case_id'],start=q['start'],assumption=label,shared_W=value,
            known_network_only_W=12000 if label=='network_only' else None,
            all_external_declared=value is not None,server_kW=x['server_kW'],it_kW=y['it_kW'],it_kWh=y['it_kWh'],
            duration_s=q['duration_s'],formal=False,other_external_unknown=value is None))

def write_time(out,series,alt,comparisons):
    sets={key:[r for r in series+alt if r['series']==key] for key in ('day','ref','hold','linear','transition','gap')}
    for r in comparisons:
        b=sets['ref'][r['slot']]
        r['ref_kW']=b['server_kW']
        assert abs(b['server_kW']-r['hold_kW'])<=1e-6
    for a,b in zip(sets['transition'],sets['gap'],strict=True):
        for k in ('start','slot','duration_s','C_W','R_W','idle_W','run_cards'):assert a[k]==b[k]
        if a['slot']!=2:
            assert a['server_kW']==b['server_kW'] and a['server_kWh']==b['server_kWh']
    summary=[]
    for key,ss in sets.items():
        stats=interval(ss)
        summary.append(dict(series=key,mode=ss[0]['mode'],windows=len(ss),formal=False,
            **stats,it_valid_s=interval(ss,'it_kW')['valid_s'],it_energy_kWh=None))
    write(out/'series.csv',series)
    write(out/'contrasts.csv',alt)
    write(out/'summary.csv',summary)
    write(out/'comparison.csv',comparisons)
    write(out/'rebound.csv',[r for r in comparisons if r['above_reference']])
    write(out/'gaps.csv',[dict(series=r['series'],case_id=r['case_id'],start=r['start'],duration_s=r['duration_s'],
        scope='server' if r['status']!='scenario' else 'external_IT',server_valid_s=r['duration_s'] if r['status']=='scenario' else 0,
        reason=r['reason'] or 'shared_W absent',it_valid_s=0,known_idle_W=r['idle_W'],known_B_W=r['B_W'])for r in series])
    print([(s['series'],s['valid_s'],s['mean_kW'],s['peak_kW'],s['known_kWh'])for s in summary])
