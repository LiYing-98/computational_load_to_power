"""Independent entry after generation. Only aligned, group-domain scores."""
import argparse, bisect, hashlib, math
from pathlib import Path
from plan_generate import J,read,write,dump,require

def evaluate(events,obs,key,origin=0.,coverage=.95):
    require(0<coverage<=1,'coverage')
    pred=[r for r in events if r['group_key']==key]
    actual=[r for r in obs if r['group_key']==key]
    require(pred and actual,'missing_group')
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
            local.append(dict(group_key=key,domain='group',origin_s=origin,min_coverage=coverage,scale_s=step,start_s=x,end_s=y,valid_s=ss,
                              eligible=not reason,reason=reason,actual_W=oa/ss if ss else None,predicted_W=op/ss if ss else None,
                              actual_kWh=oa/J if ss else None,predicted_kWh=op/J if ss else None,
                              abs_error_W=abs(op-oa)/ss if ss else None,signed_error_kWh=(op-oa)/J if ss else None))
        if step==60:
            minutes={round(r['start_s'],8):r['eligible'] for r in local}
        intervals.extend(local)
        good=[r for r in local if r['eligible']]
        s=sum(r['valid_s'] for r in good)
        de=math.fsum(r['signed_error_kWh'] for r in good)
        summaries.append(dict(group_key=key,domain='group',origin_s=origin,min_coverage=coverage,scale_s=step,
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
    a=cli.parse_args()
    ex,ob=read(a.intervals),read(a.observed)
    windows,scores=[],[]
    for origin,cov in [(0,.95),(0,.99),(30,.95)]:
        w,s=evaluate(ex,ob,a.group,origin,cov)
        windows+=w
        scores+=s
    write(a.out/'windows.csv',windows)
    write(a.out/'scores.csv',scores)
    dump(a.out/'inputs.json',{k:hashlib.sha256(getattr(a,k).read_bytes()).hexdigest() for k in ['intervals','observed']})
    print('OK',a.group,'slices',len(scores),'scored',sum(s['status']=='scored' for s in scores))
if __name__=='__main__':
    main()

