"""Independent entry after generation. Only aligned, group-domain scores."""
import argparse, bisect, hashlib, math
from pathlib import Path
from datetime import datetime,timedelta
if __package__:
    from .plan_generate import J,read,write,dump,require
    from .identity import audit_identity
else:
    from plan_generate import J,read,write,dump,require
    from identity import audit_identity

def evaluate(events,obs,key,origin=0.,coverage=.95,clock=None):
    require(0<coverage<=1,'coverage')
    pred=[r for r in events if r['group_key']==key]
    actual=[r for r in obs if r['group_key']==key]
    require(pred and actual,'reject_group')
    require(clock in ('relative','calendar'),'explicit_clock_required')
    physical,cards=audit_identity(pred,actual,key)
    ref=pred[0]
    anchor=ref.get('clock_origin')
    epoch=datetime.fromisoformat(anchor) if anchor else None
    if epoch is not None:
        require(epoch.tzinfo is not None,'reject_clock')
    if clock=='calendar':
        require(epoch is not None,'missing_clock')
        origin-=(epoch-epoch.replace(hour=0,minute=0,second=0,microsecond=0)).total_seconds()
    for row in pred+actual:
        require(row['domain']=='group','reject_domain')
        for f in ('plan_id','scenario_id','seed'):
            if row.get(f) not in ('',None):
                require(str(row[f])==str(ref[f]),'reject_plan')
        if clock=='calendar':
            require(row.get('clock_origin') and row.get('plan_id'),'missing_clock_or_plan')
        if row.get('clock_origin'):
            t=datetime.fromisoformat(row['clock_origin'])
            require(t.tzinfo is not None and epoch==t,'reject_clock')
            if row.get('timezone'):
                require(row['timezone']==t.isoformat()[-6:],'reject_clock')
        elif row.get('timezone'):
            require(epoch is not None and row['timezone']==epoch.isoformat()[-6:],'reject_clock')
    identity=dict(**physical,plan_id=ref['plan_id'],scenario=ref['scenario_id'],seed=ref['seed'],clock=clock,clock_origin=anchor if clock=='calendar' else None,
                  timezone=epoch.isoformat()[-6:] if clock=='calendar' else None)
    require(len({(r['plan_id'],r['scenario_id'],r['seed']) for r in pred})==1,'mixed_predictions')
    require(all(r['domain']=='group' for r in actual+pred),'domain')
    def bounds(data):
        data.sort(key=lambda x:float(x['start_s']))
        prev=-math.inf
        for r in data:
            x,y=float(r['start_s']),float(r['end_s'])
            require(math.isfinite(x) and math.isfinite(y) and prev<=x<y,'bad_intervals')
            prev=y
    bounds(pred)
    bounds(actual)
    obs_end=[float(r['end_s']) for r in actual]
    start,stop=float(pred[0]['start_s']),float(pred[-1]['end_s'])
    common=[]
    for p in pred:
        if p['group_W'] in (None,''):
            continue
        a,b=float(p['start_s']),float(p['end_s'])
        idx=bisect.bisect_right(obs_end,a)
        while idx<len(actual):
            r=actual[idx]
            u,v=float(r['start_s']),obs_end[idx]
            if u>=b:
                break
            require(str(r['valid']) in ('0','1'),'mask')
            if str(r['valid'])=='1':
                left,right=float(r['left_W']),float(r['right_W'])
                require(all(math.isfinite(h) and h>=0 for h in (left,right,float(p['group_W']))),'power')
                slope=(right-left)/(v-u)
                common.append((max(a,u),min(b,v),float(p['group_W']),left,slope,u))
            idx+=1
    def visible(data,where):
        edges=[(float(r['start_s']),float(r['end_s'])) for r in data if where(r)]
        stops=[v for _,v in edges]
        def measure(x,y):
            j=bisect.bisect_right(stops,x)
            h=0.
            while j<len(edges) and edges[j][0]<y:
                a,b=edges[j]
                h+=min(b,y)-max(a,x)
                j+=1
            return h
        return measure
    measured=visible(actual,lambda r:str(r['valid'])=='1')
    known=visible(pred,lambda r:r['group_W'] not in ('',None))
    intervals=[]
    summaries=[]
    for step in [60,900,3600,0]:
        bins=[]
        if step:
            k0=math.floor((start-origin)/step)
            k1=math.ceil((stop-origin)/step)
            for k in range(k0,k1):
                bins.append((max(start,origin+k*step),min(stop,origin+(k+1)*step)))
        else:
            bins=[(start,stop)]
        i=0
        local=[]
        for x,y in bins:
            ss=oa=op=0.
            while i<len(common) and common[i][1]<=x:
                i+=1
            j=i
            while j<len(common) and common[j][0]<y:
                left,right,pw,ow,rate,anchor=common[j]
                a,b=max(x,left),min(y,right)
                if a<b:
                    ss+=b-a
                    oa+=(b-a)*(ow+rate*((a+b)/2-anchor))
                    op+=(b-a)*pw
                j+=1
            if step==60:
                ok=(ss+1e-9>=60*coverage)
            elif step:
                ok=all(minutes.get(round(x+60*k,8),False) for k in range(step//60))
            else:
                ok=ss>0
            tail=bool(step and y-x<step-1e-9)
            reason='no_common_support' if not ss else 'tail' if tail else 'minute_coverage' if not ok else ''
            k,m=known(x,y),measured(x,y)
            local.append(dict(**identity,width_s=y-x,known_card_h=cards*k/3600 if cards else None,unknown_card_h=cards*(y-x-k)/3600 if cards else None,known_support_s=k,measured_support_s=m,known_reason='unknown_resource' if k<y-x-1e-8 else '',
                              observed_reason='measurement_gap' if m<y-x-1e-8 else '',group_key=key,domain='group',origin_s=origin,min_coverage=coverage,scale_s=step,start_s=x,end_s=y,valid_s=ss,local_start=(epoch+timedelta(seconds=x)).isoformat() if clock=="calendar" else None,
                              eligible=not reason,reason=reason,actual_W=oa/ss if ss else None,predicted_W=op/ss if ss else None,
                              actual_kWh=oa/J if ss else None,predicted_kWh=op/J if ss else None,
                              abs_error_W=abs(op-oa)/ss if ss else None,signed_error_kWh=(op-oa)/J if ss else None))
        if step==60:
            minutes={round(r['start_s'],8):r['eligible'] for r in local}
        intervals.extend(local)
        good=[r for r in local if r['eligible']]
        s=sum(r['valid_s'] for r in good)
        de=math.fsum(r['signed_error_kWh'] for r in good)
        summaries.append(dict(**identity,group_key=key,domain='group',origin_s=origin,min_coverage=coverage,scale_s=step,
                             n=len(good),n_total=len(local),valid_s=s,
                             MAE_W=math.fsum(r['abs_error_W']*r['valid_s'] for r in good)/s if s else None,
                             bias_W=de*J/s if s else None,signed_error_kWh=de if s else None,
                             maximum_W=max((r['abs_error_W'] for r in good),default=None),
                             status='scored' if s else 'insufficient_support'))
    return intervals,summaries

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--intervals',required=True,type=Path)
    cli.add_argument('--observed',required=True,type=Path)
    cli.add_argument('--group',default='g1')
    cli.add_argument('--out',required=True,type=Path)
    cli.add_argument('--clock',choices=['calendar','relative'],required=True)
    a=cli.parse_args()
    ex,ob=read(a.intervals),read(a.observed)
    windows,scores=[],[]
    for origin,cov in [(0,.95),(0,.99),(30,.95)]:
        w,s=evaluate(ex,ob,a.group,origin,cov,a.clock)
        windows+=w
        scores+=s
    write(a.out/'windows.csv',windows)
    write(a.out/'scores.csv',scores)
    dump(a.out/'inputs.json',{k:hashlib.sha256(getattr(a,k).read_bytes()).hexdigest() for k in ['intervals','observed']})
    print('OK',a.group,'slices',len(scores),'scored',sum(s['status']=='scored' for s in scores))
if __name__=='__main__':
    import sys
    try:main()
    except ValueError as exc:
        print('REJECT',str(exc),file=sys.stderr)
        raise SystemExit(2)

