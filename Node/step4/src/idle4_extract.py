"""重算两组原件。首次或复核运行，离线常规重放仅读取已公开的派生统计。"""
from idle4_fetch import D, files
from common4 import *
import numpy as np
import fitz

def scalar(x):return round(float(x),8)
def vector():
    doc=fitz.open(D/'NSF.pdf')
    p=doc[4]
    bars=[r['rect']for r in p.get_drawings()if r['type']=='f'and r['rect'].width<5 and abs(r['rect'].y1-520.16)<.1]
    assert len(bars)==44 and 'E5-2680' in p.get_text()
    # Visual mapping follows the colors in Fig. 1. 0 W and 80 W at 520.16 and 399.56 pt.
    assert all(bars[i].x0<bars[i+1].x0 for i in range(len(bars)-1)if i%11!=10)
    return [dict(c_state=cs,active_cores=j,y_top_pt=round(bars[11*i+j].y0,3),
                 estimated_W=round((520.16-bars[11*i+j].y0)*80/(520.16-399.56),1))for i,cs in enumerate(['C0','C1','C3','C6'])for j in range(11)]

def micro():
    t=' '.join(re.sub(r'<[^>]+>',' ',(D/'7313.html').read_text(encoding='utf8')).split())
    rows=re.findall(r'(P[012B]) ([0-9A-F-]+) ([0-9,-]+) ([0-9.]+) ([0-9.]+)',t)
    assert len(rows)==60
    return [dict(policy=p,config=c,cpu_set=s,CorWatt=float(cw),PkgWatt=float(pw),duration_s=30) for p,c,s,cw,pw in rows]

def trace():
    file=D/'PROF.csv'
    b=file.read_bytes()
    assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()=='6221478cc5478667edb881d4ed3ed1fd33199ec5'
    with file.open()as f:
        assert next(f).strip().split(',')==['timestamp','elapsed_seconds','psys_power_watts','package-1_power_watts','package-1-dram_power_watts','package-0_power_watts','package-0-dram_power_watts']
        first=next(f).split(',')[0]
        for row in f:pass
        last=row.split(',')[0]
    a=np.loadtxt(file,delimiter=',',usecols=range(1,7),skiprows=1)
    t=a[:,0]-a[0,0]
    dt=np.diff(t)
    assert len(a)==367291 and np.isfinite(a).all()and np.min(dt)>0 and np.max(dt)<.02
    assert (a[:,[2,4]]>0).all()
    span=(datetime.datetime.fromisoformat(last)-datetime.datetime.fromisoformat(first)).total_seconds()
    assert abs(t[-1]-span)<.001
    audit=dict(rows=len(t),first=first,last=last,elapsed_s=scalar(t[-1]),wall_span_s=span,
               dt_s={k:scalar(f(dt))for k,f in zip(('min','median','max'),(np.min,np.median,np.max))})
    scales=[];means={}
    for name,x in zip(['psys','pkg1','dram1','pkg0','dram0','pkg0+1'],[*a[:,1:].T,a[:,2]+a[:,4]]):
        # P[i] is assigned to (t[i-1],t[i]]. The first poll lacks a known interval.
        e=np.cumsum(np.r_[0.,x[1:]*dt])
        means[name]=dict(Nzero=int((x==0).sum()),min_W=scalar(x.min()),max_W=scalar(x.max()),mean_all_W=scalar(np.mean(x)),
                         weighted_W=scalar(e[-1]/t[-1]),nominal_10ms_W=scalar(.01*x[1:].sum()/t[-1]))
        if name not in ('pkg0','pkg1','pkg0+1'):continue
        for win in (1,10,60,300,900):
            tt=np.arange(1+int(t[-1]//win))*win
            y=np.diff(np.interp(tt,t,e))/win
            assert abs(y.sum()*win - np.interp(tt[-1],t,e))<.0001
            scales.append(dict(window_id='ITRACE_0',scope=name,seconds=win,bins=len(y),independent_series=1,
                               remainder_s=scalar(t[-1]-tt[-1]),mean_W=scalar(y.mean()),sd_W=scalar(y.std()),
                               min_W=scalar(y.min()),p05_W=scalar(np.quantile(y,.05)),median_W=scalar(np.median(y)),
                               p95_W=scalar(np.quantile(y,.95)),max_W=scalar(y.max())))
    assert [round(means[j]['mean_all_W'],2)for j in ('pkg0','pkg1','dram0','dram1','psys')]==[75.21,88.76,8.79,10.6,468.83]
    return dict(audit=audit,means=means,scales=scales)

if __name__=='__main__':
    keep=['PROF.csv','PROFscript.txt','README.txt','PROFpdf.pdf','7313.html','9686.html','HPEC.pdf','MAGMA.pdf','NSF.pdf','UCF.pdf','Variations.pdf']
    hashes={k:sha(D/k)for k in keep}
    data=dict(hashes=hashes,policy=vector(),epyc=micro(),**trace())
    path=R/'idle/evidence.json'
    if path.exists():
        ref=json.loads(path.read_text(encoding='utf-8'))
        assert all(data[k]==ref[k]for k in ('policy','epyc','means','audit','scales')), '原始派生结果变化，请检查版本'
        print('原件变化', [k for k in hashes if hashes[k]!=ref['hashes'].get(k)])
    else:save(path,data)
    print(data['audit'],data['means']['pkg0+1'])
