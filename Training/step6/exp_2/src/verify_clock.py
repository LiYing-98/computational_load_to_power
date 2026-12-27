"""Stdlib only. Reintegrate individual native samples clipped to a union of bad intervals.
This path does not read the other program's masks or calculated power until comparison.
"""
import datetime,statistics,zipfile,sys,hashlib,re,csv,json,math,bisect
from array import array
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def table(p):
    with (root/p).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def read(path):
    with zipfile.ZipFile(path)as z:
        keep={v['run_id'][1:]for v in table('audit/history_jobs.csv') if v['hosts']=='1'}
        raw={};spans=[]
        for p in z.namelist():
            m=re.search(r'_slurmid_(\d+)_node_.*\.log$',p)
            if not m or m[1]not in keep:continue
            t=array('q');v=array('q')
            with z.open(p)as f:
                hdr=f.readline();gpu=b'gpu-0[mW]'in hdr
                assert gpu or b'cpu-0[uJ]'in hdr
                for line in f:
                    if not line.strip()or line.startswith(b'#'):continue
                    a=line.split()
                    t0=datetime.datetime.fromisoformat(a[0].decode())
                    dif=t0-datetime.datetime(1970,1,1)
                    t.append((dif.days*86400+dif.seconds)*10**6+dif.microseconds)
                    if gpu:
                        pts=list(map(int,a[2:6]));assert min(pts)>=0
                        v.append(sum(pts))
                    else:v.append(int(a[2])+int(a[4]))
                name='N'+m[1],'G_W'if gpu else 'Cp_W'
                dt=[t[i]-t[i-1]for i in range(1,len(t))]
                th=3*statistics.median(dt)
                assert min(dt)>0 and name not in raw
                spans.extend((t[i],t[i+1])for i,d in enumerate(dt)if d>th or (not gpu and v[i]>v[i+1]))
                raw[name]=(t,v,gpu)
    return raw,spans
def check(repo):
    raw,spans=read(repo/'CPU/step2/01_data/raw/dataset.zip')
    assert len(raw)==10
    q=900000000
    start=(max(t[0]for t,v,g in raw.values())//q+1)*q;end=start+24*q
    allspans=sorted([(a,1)for a,b in spans]+[(b,-1)for a,b in spans]+[(end,0)])
    cut=start;blocks=[];n=0
    for edge,change in allspans:
        if n==0 and edge>cut and cut<end:blocks.append((cut,min(end,edge)))
        n+=change;cut=max(edge,start)
    measured=[];checks=[]
    for i in range(24):
        a=start+i*q;b=a+q
        common=[(max(a,u),min(b,w))for u,w in blocks if u<b and w>a]
        duration=sum(w-u for u,w in common)
        assert duration>=855000000
        for (name,k),(t,v,gpu)in raw.items():
            integrals=[]
            for left,right in common:
                j=bisect.bisect_right(t,left)-1
                while j+1<len(t) and t[j]<right:
                    p=max(left,t[j]);r=min(right,t[j+1]);u=t[j+1]-t[j]
                    if gpu:
                        mean=(v[j]+(v[j+1]-v[j])*(p+r-2*t[j])/(2*u))/1000
                    else:mean=(v[j+1]-v[j])/u
                    integrals.append(mean*(r-p));j+=1
            measured.append((name,i,k,duration,math.fsum(integrals)/duration))
    compare={(v['run_id'],int(v['step'])):v for v in table('audit/coincidence.csv')}
    alt=[(start+int(x['from_us']),start+int(x['to_us']))for x in table('audit/coincidence_mask.csv')]
    assert alt==blocks
    for name,i,k,duration,w in sorted(measured):
        row=compare[name,i]
        assert int(row['valid_us'])==duration
        delta=w-float(row[k])
        assert abs(delta)<1e-6
        checks.append(dict(job=name,step=i,channel=k,valid_us=duration,independent_W=w,difference_W=delta))
    print('independent co-timed checks',len(checks),'mask spans',len(blocks),'max W',max(abs(v['difference_W'])for v in checks))
    if '--write'in sys.argv:
        with (root/'tests/clock.csv').open('x',encoding='utf-8-sig',newline='')as f:
            c=csv.DictWriter(f,list(checks[0]),lineterminator='\n');c.writeheader();c.writerows(checks)
if __name__=='__main__':check(Path(sys.argv[1]))
