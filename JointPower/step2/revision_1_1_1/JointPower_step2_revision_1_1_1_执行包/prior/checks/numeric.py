"""Independent read-only integration. python -I -S -B numeric.py NEW BASE [workers]"""
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import csv,gzip,sys,hashlib,json,math
def need(cond,where):
    if not cond: raise ValueError(where)
def check(a,b,where):
    need(math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-6),(a,b,where))
def read(f):return json.loads(f.read_bytes())
def sha(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def track(job):
    root,old,tag=job
    r=root/'results'/tag
    s=read(r/'summary.json')
    cfg=read(root/'configs'/('site_'+tag[0]+'.json'))
    start=datetime.fromisoformat(s['start'])
    stop=datetime.fromisoformat(s['end'])
    n=int((stop-start).total_seconds())
    need(n==s['duration_s'] and n==3600*s['hours'] and n==s['quarters']*900,tag)
    series=['segments.csv.gz','quarter.csv','hour.csv','day.csv','month.csv']
    for name in series:
        h=sha(r/name)
        need(h==sha(old/'results'/tag/name),tag+name)
        if tag.endswith('_resume'):need(h==sha(root/'results'/tag.removesuffix('_resume')/name),'resume '+tag+name)
    count=0
    power=['infer_gpu','train_gpu','bare','cpu_split','residual_split','direct','whole','server','shared','it','cooling','aux','loss','center']
    sums=[[] for _ in power]
    t=start
    curr=0.0
    seconds=0
    Q=[]
    errors=[0.]*4
    deficits=[]
    U=[];outside=[];cap1=[];cap2=[];ex1=[];ex2=[];minT=[];maxT=[]
    with gzip.open(r/series[0],'rt',encoding='utf8') as f:
        rows=csv.reader(f)
        hdr=next(rows)
        pos={k:hdr.index(k) for k in hdr}
        indices=[pos[k+'_kW'] for k in power]
        for a in rows:
            count+=1
            dt=int(a[pos['duration_s']])
            need(dt>0 and a[pos['start']]==t.isoformat(),(tag,count,'gap'))
            t+=timedelta(seconds=dt)
            need(a[pos['end']]==t.isoformat() and float(a[pos['center_valid_s']])==dt,(tag,count,'end'))
            w=[float(a[j]) for j in indices]
            need(all(math.isfinite(p) and p>=0 for p in w),(tag,count,'power'))
            e=[abs(sum(w[:7])-w[7]),abs(w[7]+w[8]-w[9]),abs(sum(w[9:13])-w[13]),
               abs(w[9]/cfg['eta_IT']+(w[10]+w[11])/cfg['eta_nonIT']-w[13])]
            errors=list(map(max,errors,e))
            for arr,v in zip(sums,w):arr.append(dt*v/3600)
            for j,x,y in [(0,cap1,ex1),(1,cap2,ex2)]:
                name=['infer','train'][j]
                x.append(float(a[pos[name+'_capped_s']])/3600)
                y.append((float(a[pos[name+'_pre_kW']])-w[j])*dt/3600)
            U.append(float(a[pos['unmet_s']]))
            outside.append(float(a[pos['out_band_s']]))
            minT.append(float(a[pos['T_min_C']]))
            maxT.append(float(a[pos['T_max_C']]))
            deficits.append(float(a[pos['shortfall_kWh']]))
            while dt:
                d=min(dt,900-seconds)
                curr+=d*w[13]/3600
                seconds+=d;dt-=d
                if seconds==900:Q.append(curr);curr=0.;seconds=0
    need(max(errors)<1e-6 and t==stop and not seconds and len(Q)==n//900,(tag,errors,t,len(Q)))
    values={k+'_kWh': math.fsum(x) for k,x in zip(power,sums)}
    values.update(pue=values['center_kWh']/values['it_kWh'],peak_15m_kW=max(Q)*4,
                  unmet_s=math.fsum(U),out_band_s=math.fsum(outside),shortfall_kWh=math.fsum(deficits),
                  infer_capped_s=math.fsum(cap1)*3600,train_capped_s=math.fsum(cap2)*3600)
    need(s['cooling_satisfied']==(not values['unmet_s']) and s['within_band']==(not values['out_band_s']),tag)
    need(s['energy_complete'] is True and s['thermal_complete'] is True,tag)
    for k,v in values.items():check(v,s[k],(tag,k))
    ties=[i for i,q in enumerate(Q) if math.isclose(q,max(Q),abs_tol=1e-9,rel_tol=1e-12)]
    need((start+timedelta(seconds=ties[0]*900)).isoformat()==s['peak_15m_at'] and len(ties)==s['peak_15m_ties'],(tag,ties[:5],s['peak_15m_ties']))
    hourly=[sum(Q[z:z+4]) for z in range(0,len(Q),4)]
    for secs,name,computed in [(900,'quarter',Q),(3600,'hour',hourly)]:
        with (r/(name+'.csv')).open(encoding='utf-8-sig') as f:
            for j,(record,y) in enumerate(zip(csv.DictReader(f),computed,strict=True)):
                need(record['start']==(start+timedelta(seconds=j*secs)).isoformat() and int(record['duration_s'])==secs,(tag,name,j))
                check(float(record['center_kWh']),y,(tag,name,j))
    return dict(track=tag,events=count,quarters=len(Q),hours=len(hourly),**values,peak_at=s['peak_15m_at'],ties=len(ties),
                train_cut_kWh=math.fsum(ex2),infer_cut_kWh=math.fsum(ex1),min_temp=min(minT),max_temp=max(maxT),max_balance_kW=errors)
if __name__=='__main__':
    root,old=map(Path,sys.argv[1:3])
    for folder,digest in [(root,'ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e'),(old,'8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b')]:
        need(sha(folder/'manifest.json')==digest,'wrong manifest')
        for k,v in read(folder/'manifest.json')['files'].items():
            need(sha(folder/k)==v['sha256'],k)
    names=[c+'/'+v for c in 'ABCD' for v in (['compat750','compat750_resume','rated','rated_resume','stress_low750','stress_high750'] if c in 'AB' else ['compat750','rated'])]
    with ProcessPoolExecutor(max_workers=int(sys.argv[3]) if len(sys.argv)>3 else 3) as ex:
        data=list(ex.map(track,[(root,old,x) for x in names]))
    totals={k:sum(d[k] for d in data) for k in ['events','quarters','hours']}
    print(json.dumps(dict(status='PASS',mode='archived power integration only',tracks=len(data),files_vs_baseline=len(data)*5,restart_pairs=4,totals=totals,rows=data),indent=2))

