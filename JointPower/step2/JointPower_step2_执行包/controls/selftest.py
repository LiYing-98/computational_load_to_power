"""Tests of the checker only. Fake arithmetic data stay in a temporary folder."""
import sys,csv,tempfile,json
from pathlib import Path
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_results as c
from check_inputs import need,stamp,HERE,get
def save(p,rs,fields):
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fields)
        w.writeheader()
        w.writerows(rs)
def generate():
    ss=get(HERE/'reference.json')['scenarios']
    for k,s in ss.items():
        m=s['manifest']
        need(stamp(m['end'])-stamp(m['start'])==timedelta(hours=s['hours']),'calendar')
        need(s['windows']==4*s['hours'],'windows')
        need(sum(v[0]*v[1] for v in s['instances'].values())*3600*s['hours']==s['inference_gpu_s'],'inventory')
        need(s['executed_gpu_s']==s['job_control']['gpu_s'],'time')
    s=ss['C']
    t=stamp(s['manifest']['start'])
    T=[0,86400+5*3600+77,172800+11*3600+172,259200]
    q=[]
    for i in range(288):
        overlap=[max(0,min(r,900*(i+1))-max(l,900*i)) for l,r in zip(T,T[1:])]
        ns=sum(a*b for a,b in zip(overlap,[2,2,1]))
        gs=sum(a*b for a,b in zip(overlap,[5,6,3]))
        z=dict(start=(t+timedelta(seconds=900*i)).isoformat(),end=(t+timedelta(seconds=900*(i+1))).isoformat(),center_valid_s=900,
               active_node_s=ns,active_gpu_s=gs,unused_gpu_s=4*ns-gs,inference_gpu_s=7200)
        # Test-vector values for the arithmetic checker, never feed these numbers to JointPower.
        z.update(dict(zip(c.ENERGY,[2,1,1,1,1,0,1,7,1,8,1,1,1,11],strict=True)))
        q.append(z)
    def acc(a):
        return dict(start=a[0]['start'],end=a[-1]['end'],**{k:sum(z[k] for z in a) for k in c.FIELDS[2:]})
    h=[acc(q[i:i+4]) for i in range(0,len(q),4)]
    s=dict(acc(q),energy_complete=True,formal=False,scope='planning',scenario_id=s['scenario_id'],business_version=s['business_version'],pue=11/8,peak_15m_kW=44)
    return q,h,s
def main():
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        q,h,s=generate()
        for data,prefix,index in [(q,'quarters','window_index'),(h,'hourly','hour_index')]:
            a=[{index:i,**{k:r[k] for k in ['start','active_node_s','active_gpu_s']}} for i,r in enumerate(data)]
            save(p/('physical_'+prefix+'.csv'),a,list(a[0]))
        def run():
            save(p/'quarter.csv',q,c.FIELDS)
            save(p/'hour.csv',h,c.FIELDS)
            (p/'summary.json').write_text(json.dumps(s))
            return c.run('C',p,p)
        need(run()['status']=='PASS','positive path')
        negative=0
        for row,k,v in [(q[116],'active_gpu_s',5400),(q[236],'active_node_s',900),(q[0],'center_kWh',100),
                        (q[45],'it_kWh',float('nan')),(q[203],'center_valid_s',899),(h[8],'unused_gpu_s',0),
                        (h[4],'start',h[3]['start']),(s,'pue',1),(s,'business_version','x'),(s,'peak_15m_kW',43),
                        (s,'formal',True),(s,'energy_complete',False)]:
            original=row[k]
            row[k]=v
            try: run()
            except ValueError: negative+=1
            else: raise AssertionError(k)
            finally:row[k]=original
        need(negative==12 and run()['status']=='PASS','negative path')
        print('PASS: four reference calendars, one C arithmetic fixture, 12 expected rejections. No power model tested.')
if __name__=='__main__':main()
