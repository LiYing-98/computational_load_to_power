"""Independent source qualification. No redistribution of external sample points."""
from common import *
import io,zipfile
import numpy as np,pandas as pd

def external():
    ref=keyed(PIN/'Training/step2/survey/x09_runs.csv')
    inv=keyed(T/'step2/survey/x09_inventory.csv','member_id')
    x=load(SURVEY/'X09_meta')
    archive=SURVEY/'X09_zip'
    with archive.open('rb') as f:assert hashlib.file_digest(f,'md5').hexdigest()==x['files'][0]['computed_md5']
    assert x['version']==1
    out=[];seen={};traces=set()
    with zipfile.ZipFile(archive) as z:
        lic=z.read(next(n for n in z.namelist() if n.endswith('/LICENSE')))
        assert b'Attribution-NonCommercial-NoDerivatives 4.0' in lic
        for j,n in enumerate(sorted(i for i in z.namelist() if i.lower().endswith('.csv')),1):
            key=f'X09_{j:03d}';data=z.read(n);h=sha(data);u=inv[key];assert h==u['sha256']
            refid=seen.setdefault(h,key)
            assert refid==u['reference']
            r=dict(source_id='X09',key=key,distinct_key=refid,hardware=u['gpu_type'],task=u['task'],joint_with_S01=False)
            out.append(r)
            if key!=refid:
                r.update(status='duplicate',reason='identical bytes')
                continue
            v=ref[key];card=u['gpu_type'];multi=card!='RTX3060'
            col='cpu_power_W' if multi else 'CPU Package Power [W]'
            gc=[f'gpu{i}_power_W' for i in range(8)] if multi else ['GPU Power [W]']
            fields=(['timestamp'] if multi else ['Date','Time'])+[col]+gc
            frame=pd.read_csv(io.BytesIO(data),encoding='latin1',usecols=fields,dtype=str)
            cc=pd.to_numeric(frame[col],errors='coerce')
            time=pd.to_datetime(frame.timestamp if multi else frame.Date+' '+frame.Time,format='ISO8601' if multi else '%d.%m.%Y %H:%M:%S.%f',errors='coerce')
            ok=time.notna()
            r.update(cpu_field=col,reported_unit='W',gpu_columns=len(gc),physical_host='unverified',installed_sockets='unknown',rows_with_time=int(ok.sum()),invalid_time=int((~ok).sum()),cpu_numeric_at_valid_time=int(cc[ok].notna().sum()))
            if not ok.any():
                assert v['status']=='unresolved_clock'
                r.update(status='excluded',reason='time missing (no hour), no interpolation')
                continue
            clock=time[ok];t=np.rint((clock-clock.iloc[0]).dt.total_seconds().to_numpy()*1e6).astype(np.int64)
            c=cc[ok].to_numpy(float);g=frame.loc[ok,gc].apply(pd.to_numeric,errors='coerce').to_numpy(float)
            fp=sha(clock.iloc[0].isoformat().encode()+t.astype('<i8').tobytes()+g.astype('<f8').tobytes())
            assert fp not in traces;traces.add(fp)
            d=np.diff(t);r['nonpos']=int((d<=0).sum())
            assert int(v['cpu_readings'])==r['cpu_numeric_at_valid_time']
            if r['nonpos']:
                assert v['status']=='clock_or_coverage_excluded'
                r.update(status='excluded',reason='non-positive interval')
                continue
            assert v['status']=='ok'
            step=np.median(d);vg=(np.isfinite(g)&(g>=0)).all(axis=1)
            joint=vg[1:]&vg[:-1]&(d<=3*step);vc=np.isfinite(c)&(c>=0);cm=joint&vc[1:]&vc[:-1]
            close(d[joint].sum()/1e6,v['valid_s'])
            r.update(median_dt_s=step/1e6,span_s=t[-1]/1e6,gpu_valid_s=d[joint].sum()/1e6,cpu_joint_s=d[cm].sum()/1e6)
            if not cm.any():
                assert not v['cpu_reported_package_W'] and r['cpu_numeric_at_valid_time']==0
                r.update(status='missing_cpu',reason='8 GPU columns available, CPU unavailable')
                continue
            w=(c[:-1]+c[1:])*0.5
            result=weighted(w[cm],d[cm])
            close(result,v['cpu_reported_package_W'],1e-7)
            close(r['cpu_joint_s'],v['cpu_common_s'])
            ds=np.maximum(0,np.minimum(t[1:],900000000)-t[:-1]);ds[~cm]=0
            assert ds.sum()>=855000000 and 900<=r['span_s']<1800
            r.update(status='separate_only',reason='one complete observed quarter, different reported sensor/domain, host identity and links unverified',
                cpu_mean_W=result,prior_difference_W=result-float(v['cpu_reported_package_W']),
                first900_valid_s=ds.sum()/1e6,first900_W=weighted(w,ds),
                sensor_repeat_fraction=float((np.diff(c)==0).mean()),complete_quarters=1)
    assert len(out)==95 and len(seen)==len(ref)==72
    put('audit/external/x09.csv',out)
    print('X09',collections.Counter((r['hardware'],r['status']) for r in out))
    # The PDF anchors were visually checked at source pages 9, 11, 12 and 19.
    src=R/'Node/step3/.runtime/hwrev/N03.pdf'
    assert digest(src)=='05925cf384a9f404f5f697907d29499acbc0197a3ef4e4419aa15bd6ec496383'
    v=read(PIN/'Node/step4/audit/vinnana.csv'); assert len(v)==6
    for a in v:
        for k in ('active_GPU','added_processes','mean_s','CPU_W','sd_W','node_W','idle_reported_W'):a[k]=float(a[k])
        assert a['mean_s']<900 and a['replicates']=='10'
        within=next(b for b in v if b['active_GPU']==a['active_GPU'] and float(b['added_processes'])==0)
        a.update(denominator='one published mean of ten tests',CPU_minus_idle_W=a['CPU_W']-a['idle_reported_W'],
            CPU_minus_plain1_W=a['CPU_W']-v[0]['CPU_W'] if not a['added_processes'] else '',
            mixed_minus_plain_W=a['CPU_W']-within['CPU_W'] if a['added_processes'] else '',same_host='reported',gpu_installed=4,quarter_test='unsupported',cpu_label='Linux perf / Intel RAPL, two CPUs, exact domain unverified')
        close(a['CPU_minus_idle_W'],a['vs_idle_W'])
        if a['added_processes']:close(a['mixed_minus_plain_W'],a['vs_training_W'])
    put('audit/external/vinnana.csv',v)
    hardware=read(R/'CPU/step3/02_data_audit/hardware_inventory.csv')
    for a in hardware:
        a['original_namespace']='CPU/step3'
        a['Step5_use']='S01 reference only' if a['hardware_config_id']=='KESTREL' else 'inventory only'
        a['per_run_confirmed']=False
    put('audit/external/hardware.csv',hardware)
    L=[dict(path=pathref(p),sha256=digest(p),bytes=p.stat().st_size) for p in (src,archive,SURVEY/'X09_meta',SURVEY/'X09_paper')]
    put('audit/external/readback.csv',L)
if __name__=='__main__':external()
