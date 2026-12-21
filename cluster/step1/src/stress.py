"""C5. Deterministic changes, not confidence bounds."""
from copy import deepcopy
from collections import defaultdict
from math import fsum
from .io1 import write
from .engine import solve

def stress(days,out,grid):
    by=defaultdict(list);state_rows=[]
    for q,x,parts in days:
        def record(label,kind,base_W,change_W,direction):
            base=x['server_kW'];delta=change_W/1000;t=q['duration_s']/3600
            by[kind,label,direction].append(dict(case_id=q['case_id'],start=q['start'],slot=q['slot'],
              factor=label,design=kind,direction=direction,duration_s=q['duration_s'],
              component_kW=base_W/1000,stressed_component_kW=(base_W+change_W)/1000,
              server_kW=base,stressed_server_kW=base+delta,delta_kW=delta,delta_kWh=t*delta,
              stressed_server_kWh=t*(base+delta),formal=False))
        for sign in (-1,1):
            for name in ('run','bare','resident','inactive','C','R','B'):
                base=x[name+'_W']
                record(name,'one',base,sign*base/10,sign)
            keyvals={key:fsum(p['run_W'] for p in parts.values() if p['ref_id']==key) for key in ('P0010','P0123')}
            a,b=keyvals.values()
            for label,d in [('both',a+b),('opposed',a-b)]:
                record(label,'reference',a+b,sign*d/10,sign)
            for key,w in keyvals.items():record(key,'reference',w,sign*w/10,sign)
            # Assumed jointly reachable for this stress only, use split; never re-add B.
            joint=fsum(x[n+'_W'] for n in ('run','idle','C','R'))
            record('all_split','joint',joint,sign*joint/10,sign)
        record('plus30_per_host','offset',x['B_W'],x['hosts']*30,1)
        # One deployed host, same parameters as peers except for the externally imposed state change.
        v=deepcopy(q);g=next(z for z in v['groups'] if z['id']=='H2')
        g['n']-=1;alt=dict(deepcopy(g),id='one_changed',n=1);v['groups'].append(alt)
        old=next(u for u in alt['gpu'] if u['kind']=='inactive')
        p=old['per_card_W'];r=next(u for u in alt['gpu'] if u['kind']=='resident')['per_card_W']
        old.update(kind='resident',per_card_W=r)
        y=solve(v,grid)
        assert y['status']=='scenario' and abs(y['run_W']-x['run_W'])<=1e-6
        assert all(y[k]==x[k] for k in ('hosts','cards','C_W','R_W','B_W'))
        assert y['inactive_cards']==x['inactive_cards']-1 and y['resident_cards']==x['resident_cards']+1
        assert abs(y['G_W']-x['G_W']-r+p)<1e-6
        record('inactive_to_resident','state',p,r-p,1)
        # Additional constructed shift, common 10% on each H2 resident card, including the new one.
        n=g['n']+1;dp=r/10;dn=1
        reconciled=n*dp+r*dn+dn*dp-p
        for zz in (g,alt):
            for u in zz['gpu']:
                if u['kind']=='resident':u['per_card_W']+=dp
        z=solve(v,grid)
        assert abs(z['G_W']-x['G_W']-reconciled)<1e-6
        record('count_and_parameter','state_joint',n*(p+r),reconciled,1)
        state_rows.append(dict(case_id=q['case_id'],start=q['start'],changed_group='H2',card=old['ids'],old_W=p,new_W=r,
            resident_n=n,add_n=dn,add_p_W=dp,parameter_W=n*dp,quantity_W=r*dn,interaction_W=dn*dp,
            removed_inactive_W=-p,fixed_B_W=x['B_W'],state_only_kW=y['server_kW'],joint_kW=z['server_kW'],
            joint_delta_W=reconciled,inventory_delta=y['cards']-x['cards']))
    details=[];summary=[]
    for (kind,name,d),rows in by.items():
        details.extend(rows)
        peak=max(v['stressed_server_kW'] for v in rows)
        extreme=max(abs(v['delta_kW']) for v in rows)
        total=fsum(v['delta_kWh'] for v in rows)
        ramp=max(abs(a['delta_kW']-b['delta_kW']) for a,b in zip(rows[1:],rows))
        hours=fsum(v['duration_s'] for v in rows)/3600
        summary.append(dict(factor=name,design=kind,direction=d,mean_delta_kW=total/hours,
            mean_base_kW=fsum(v['component_kW']*v['duration_s']/3600 for v in rows)/hours,
            delta_kWh=total,max_abs_delta_kW=extreme,max_adjacent_delta_change_kW=ramp,
            max_delta_starts=[v['start']for v in rows if abs(v['delta_kW'])==extreme],
            peak_kW=peak,peak_starts=[v['start']for v in rows if v['stressed_server_kW']==peak],
            energy_kWh=fsum(v['stressed_server_kWh']for v in rows),formal=False))
    write(out/'sensitivity.csv',summary)
    write(out/'sensitivity_windows.csv',details)
    write(out/'state_check.csv',state_rows)
