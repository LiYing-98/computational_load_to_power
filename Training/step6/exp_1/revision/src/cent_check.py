"""Strictly test how rounding a DC crossing changes the deployment verdict.
No imports from the planning or main calculation paths. Inputs first, cross-check the continuous results last.
"""
from base import *
def check():
    pts=rows(B/'config/source_points.csv');p=get('psu.csv')[0]
    g,c=map(Fr,(p['G_dc_W'],p['C_proxy_dc_W']))
    def q(v):
        if v is not None:return D(v.numerator)/v.denominator
    out=[]
    for family in ('Delta','HPE','Delta_nominal'):
        pairs={}
        for v in (12,54):
            src='H665'if family=='HPE'else 'D'+str(v)
            axis='observed_dc_W'if family=='Delta'else 'declared_dc_W'
            pairs[v]=sorted((Fr(t[axis]),Fr(t['eff_pct'])/100)for t in pts if t['source']==src and int(t['rail_V'])==v)
            assert len(pairs[v])==4
            assert all(x*b<a*y for (x,y),(a,b)in zip(pairs[v],pairs[v][1:])) # increasing AC
        def ac(v,d):
            assert d<=3000
            for (l,e),(h,r)in zip(pairs[v],pairs[v][1:]):
                if l<=d<=h:return d*(h-l)/((h-d)*e+(d-l)*r)
            raise ValueError(d)
        for a,n,margin in itertools.product((1,2),(9,10,11),(0,40)):
            gpu=ac(54,g/(2*a))*2*a
            lo=-((-100*(pairs[12][0][0]*a-c))//1);hi=(100*(min(3000,pairs[12][-1][0])*a-c))//1
            def room(z):return 30000-n*(margin+gpu+a*ac(12,(c+Fr(z,100))/a))
            state=dict(model=family,count12=a,count54=2*a,n=n,reserve_W=margin,low_supported_cent_W=q(Fr(lo,100)),high_supported_cent_W=q(Fr(hi,100)),room_at_low_W=q(room(lo)))
            if room(lo)<0:
                final=None
            else:
                while hi>lo:
                    mid=(lo+hi+1)//2
                    if room(mid)>=0:lo=mid
                    else:hi=mid-1
                final=lo
            out.append(dict(**state,safe_U_W=q(Fr(final,100))if final is not None else None,
                 safe_margin_W=q(room(final))if final is not None else None,
                 next_U_W=q(Fr(final+1,100))if final is not None else None,next_margin_W=q(room(final+1))if final is not None else None))
    cuts=rows(at('results/cuts.csv'));assert len(cuts)==len(out)==36
    for t in out:
        cut,=[x for x in cuts if all(str(t[k])==x[k]for k in ('model','count12','n','reserve_W'))]
        v=t['safe_U_W']
        if v is None:
            assert not cut['U_limit_W']and cut['reason']=='over_entire_supported_range'
            t.update(rounded_U_W=None,rounded_exceeds=None,scope='有效域内无可用分位点，域外不推断')
        else:
            b=D(cut['U_limit_W']);near=b.quantize(D('0.01'))
            assert v<=b<v+D('0.01') and t['safe_margin_W']>=0>t['next_margin_W']
            t.update(rounded_U_W=near,rounded_exceeds=near>v,scope='仅限分路假设，交流预留已扣，非法定安全值')
    write('results/U_cent.csv',out)
    found=[x for x in out if x['safe_U_W']is not None]
    r=dict(result='PASS',checked=len(out),within=len(found),no_supported_point=len(out)-len(found),rounded_above=sum(x['rounded_exceeds']for x in found))
    save('tests/U_cent.json',r);print(r)
if __name__=='__main__':check()
