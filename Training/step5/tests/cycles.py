"""Alternative piecewise integration at 900 second boundaries, without reconstructing the entire substitute curve."""
import sys,csv,gzip,os,math
from pathlib import Path
from itertools import groupby
from statistics import median
S=Path(__file__).resolve().parents[1];O=Path(os.environ.get('STEP5_OUT',S)).resolve()
assert __debug__ and (O==S or (S/'.runtime').resolve() in O.parents)
def get(n):
    with (O/'results/shape'/n).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
A=get('cycles_second.csv');Q=get('cycles_quarter.csv')
out=[]
with gzip.open(O/'results/meter/seconds.csv.gz','rt',encoding='utf-8-sig') as f:
    for j,ls in groupby(csv.DictReader(f),key=lambda z:z['run_id']):
        a=[v for v in A if v['run_id']==j]
        if not a:continue
        V=[(float(z['valid_s']),float(z['cpu_W'])) for z in ls]
        for z in a:
            k=int(z['candidate_s']);o=int(z['offset_s']);first=300+o
            hv=[];lv=[];peaks=[];ds=[];changes=[]
            for u in range(first,len(V)-k,k):
                b=V[u:u+k]
                if not all(t==1 for t,x in b):continue
                nums=[x for t,x in b];mu=math.fsum(nums)/k
                hv.extend(x for x in nums if x>mu);lv.extend(x for x in nums if x<=mu)
                peak=u+nums.index(max(nums))
                if peaks and peaks[-1][0]==u-k:ds.append(peak-peaks[-1][1])
                peaks.append((u,peak))
            assert len(peaks)==int(z['clean_blocks']) and median(ds)==float(z['peak_spacing_median_s'])
            approx=lambda a:math.fsum(a)/len(a)
            d=max(abs(approx(u)-float(z[field])) for u,field in [(hv,'high_W'),(lv,'low_W')])
            assert d<=1.e-5
            # Contributions of fully interior blocks cancel. Only the two cut blocks at quarter boundaries remain.
            def carry(t):
                if t<first:return 0.
                start=first+k*((t-first)//k)
                if start+k>=len(V):return 0.
                b=V[start:start+k];m=sum(v*x for v,x in b)/sum(v for v,x in b)
                return sum(v*(m-x) for v,x in V[start:t])
            for r in Q:
                if r['run_id']!=j or int(r['offset_s'])!=o:continue
                t=int(float(r['start_s']));change=(carry(t+900)-carry(t))/sum(v for v,x in V[t:t+900])
                changes.append(abs(change-float(r['change_W'])))
            assert max(changes)<1e-5
            out.append(dict(run_id=j,offset_s=o,peak_pairs=len(ds),quarters=len(changes),level_diff_W=d,max_q_diff_W=max(changes),status='PASS'))
assert len(out)==len(A) and sum(v['quarters'] for v in out)==len(Q)
with (O/'audit/independent/cycles.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=out[0].keys(),lineterminator='\n');w.writeheader();w.writerows(out)
print('short-lag alternative integral',len(out),len(Q),max(r['max_q_diff_W'] for r in out))
