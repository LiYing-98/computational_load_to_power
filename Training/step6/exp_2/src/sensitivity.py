"""Post-specified diagnostics; see audit/supplement.md. No fitted parameters."""
from lib import *
from core import split_supply,down,up,points,energy
def clock():
    a=rows('audit/coincidence.csv');d=groups(a,'run_id')
    assert len(d)==5 and all(len(v)==24 for v in d.values())
    detail=[];summary=[]
    for step,length,inc in [('civil_q15',1,1),('civil_hour',4,4),('civil_rolling',4,1),('civil_6h',24,24)]:
        for i in range(0,25-length,inc):
            parts=[];total=set();stamp=set()
            for j,r in sorted(d.items()):
                arr=r[i:i+length];ss=[int(x['valid_us'])for x in arr]
                g,c=(wavg([Q(x[k])for x in arr],ss)for k in ('G_W','Cp_W'))
                total.add(Q(sum(ss),10**6));stamp.add(arr[0]['logger_civil'])
                parts.append((j,g,c))
            assert len(total)==len(stamp)==1
            for mode,u in [('Rp240',None),('U81',81),('U88.5',Q('88.5')),('U141',141)]:
                t=[g+c+240 if u is None else split_supply('HPE',g,c,u)['node_W']for j,g,c in parts]
                assert all(v is not None for v in t)
                p=2*sum(t);mx=max(t);seconds=next(iter(total))
                detail.append(dict(scale=step,at_q=i,start_civil=next(iter(stamp)),valid_s=seconds,condition=mode,
                  **{z[0]+'_W':v for z,v in zip(parts,t)},max_node_W=mx,batch_W=p,peak_id=parts[t.index(mx)][0],
                  batch_kWh=energy(p,seconds)if step!='civil_rolling'else None,
                  peak_known_W=max(g+c for j,g,c in parts),mean_known_W=avg(g+c for j,g,c in parts),
                  duplication='五条各复制一次。时钟假设，同一有效秒，非真十机',grade='C'))
    for scale,z in groups(detail,'scale').items():
        for condition,arr in groups(z,'condition').items():
            for h in (0,40):
                b=[u['batch_W']+10*h>30000 for u in arr]
                per=[u['max_node_W']+h>3000 for u in arr]
                pk=max(arr,key=lambda u:u['batch_W'])
                summary.append(dict(scale=scale,condition=condition,reserve_W=h,n=len(arr),over_batch=sum(b),over_any=sum(per),
                    batch_pass_but_node_over=sum((not i)and j for i,j in zip(b,per)),peak_batch_kW=pk['batch_W']/1000,
                    peak_start=pk['start_civil'],peak_node_W=max(x['max_node_W']for x in arr),
                    total_kWh=sum(r['batch_kWh']for r in arr)if scale!='civil_rolling'else None,
                    Rp_batch_cap_W=down(3000-h-max(x['mean_known_W']for x in arr)),
                    Rp_each_cap_W=down(3000-h-max(x['peak_known_W']for x in arr)),
                    grade='C',scope='同一日志钟假设，前六个民用整刻起小时，分项复制压力，时段不同于作业起点'))
    save('results/clock_windows.csv',detail);save('results/clock_summary.csv',summary)
def sensitivity():
    ratio=defaultdict(list)
    for r in rows('results/rails.csv'):
        if r['source'].startswith('D'):
            p=Q(r['observed_dc_W']);q=Q(r['observed_ac_W'])
            ratio[int(r['rail_V'])].append((p,p/q))
    def ac(f,r,v,mode):
        z=ratio[r]if mode=='use_ratio'else points(f,r)
        shift={'eff_up':Q('.00005'),'eff_down':Q('-.00005')}.get(mode,0)
        if v>3000:return None
        for (x,l),(y,t)in zip(z,z[1:]):
            if x<=v<=y:return v/(l+(t-l)*(v-x)/(y-x)+shift)
    def p(f,g,c,u,mode):
        fraction={'skew55':Q('.55'),'skew60':Q('.60')}.get(mode,Q('.5'))
        a=ac(f,12,c+u,mode);b=ac(f,54,g*fraction,mode);d=ac(f,54,g*(1-fraction),mode)
        if None in (a,b,d):return None
        return a+b+d
    src=groups(rows('results/scale_windows.csv'),'scale')
    out=[];modes=['nominal','eff_up','eff_down','skew55','skew60']
    for f,u,(scale,arr) in product(('Delta','HPE'),map(Q,['81','81.03','81.04','88.5','141','150']),src.items()):
        def values(mode):
            return [p(f,Q(r['G_W']),Q(r['Cp_W']),u,mode)for r in arr]
        ref=values('nominal');assert None not in ref
        for mode in modes+(['use_ratio'] if f=='Delta'else []):
            v=values(mode);ok=None not in v
            for h in (0,40):
                changed=sum((x+h>3000)!=(y+h>3000)for x,y in zip(v,ref))if ok else None
                peak=max(v)if ok else None
                out.append(dict(family=f,scale=scale,U_W=u,reserve_W=h,mode=mode,n=len(arr),supported=sum(r is not None for r in v),
                  peak_W=peak,delta_peak_W=peak-max(ref)if ok else None,changed_windows=changed,
                  over=sum(z+h>3000 for z in v)if ok else None,margin_batch_W=30000-10*(peak+h)if ok else None,
                  jobs=30000//(peak+h)if ok else None,grade='C',note='单因素显示精度或分担假设，非厂家公差或实机测量'))
    save('results/precision.csv',out)
    q={(r['run_id'],int(r['start_q'])):r for r in src['q15']}
    order=[]
    for f,u,scale in product(('HPE','Delta'),[81,Q('88.5'),141],['hour','rolling']):
        for r in src[scale]:
            j=r['run_id'];i=int(r['start_q'])
            a=[q[j,x]for x in range(i,i+4)]
            b=wavg([p(f,Q(x['G_W']),Q(x['Cp_W']),u,'nominal')for x in a],[Q(z['valid_s']) for z in a])
            g=p(f,Q(r['G_W']),Q(r['Cp_W']),u,'nominal')
            order.append(dict(family=f,U_W=u,scale=scale,run_id=j,start_q=i,post_average_W=b,pre_average_W=g,
                      delta_W=b-g,over_changed=(b>3000)!=(g>3000),over_40_changed=(b>2960)!=(g>2960),
                      scope='只比刻钟至小时的运算顺序，非瞬时输入等效'))
    save('results/order.csv',order)
if __name__=='__main__':clock();sensitivity()
