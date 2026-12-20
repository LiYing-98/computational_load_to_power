"""Compressed inference. Diagnostic rack-PDU minus index 0 only, no admissible B/R.
Offline: locally cached git blobs + central directory and selected byte ranges.
"""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from itertools import pairwise
from math import fsum, isfinite
from statistics import correlation, mean, median, stdev, StatisticsError
import hashlib, json, re, zipfile, sys
from common5 import R, out, pct, header, read, save, sha
from interval5 import segments, align

FAMILY='CompressedCoT'
HOST='CT-H'
BASE='compressed/'
GAP='机架 PDU 相别和负载归属未核准，双卡仅索引 0 可见，无 CPU 包通道或事件级时钟'
TEMPS=('temperature','fan_speed')
LAGS=(0,1,2,3,5,7,10,15)
REPORTS={'green':'plots/data/inference_summary.json','cot':'plots/data/inference_summary_avarage.json'}
TEMPLATE=('sources','hosts','deployments','channels','windows','pairs')
SID={'green':'CT-green','cot':'CT-cot','zen':'CT-zen'}
FIELDS=('model','task','ratio')
PARENT='Characterising the Accuracy-Energy Trade-off of Compressed Chain-of-Thought in LLMs'


def audit_git(tag, tables):
    manifest='inputs/'+tag+'_files.csv'
    rows=read(manifest)
    data={}
    repo=rows[0]['repository']
    rev=rows[0]['commit']
    for row in rows:
        name=row['path']
        path=R/'.runtime/raw'/tag/row['git_blob']
        assert name not in data and repo==row['repository'] and rev==row['commit']
        assert path.stat().st_size==int(row['bytes']) and sha(path)==row['sha256']
        data[name]=path
    for name,needle in (('README.md','Gold 6326'),('README.md','2 × NVIDIA RTX A6000'),
                        ('common/monitor_gpu.py',"result.stdout.strip().split(',')"),
                        ('common/monitor_pdu.py','ePDUPhaseStatusActivePower.1')):
        assert needle in data[name].read_text('utf8')
    report=REPORTS[tag]
    tables['sources'].append(dict(
        source_id=SID[tag],study_id='CT',family_id=FAMILY,title=PARENT,version=rev,
        url='https://github.com/'+repo+'/tree/'+rev,locator=manifest+' | '+report,
        accessed='2026-12-20',license='Git 清单未见独立授权，留本机核验',
        original_unit='W, J, Wh, mWh, s',data_level='traces + aggregate' if tag=='green' else '10-run aggregate + scripts',
        input_sha256=sha(manifest),parent_ids='CT-zen' if tag=='cot' else '',notes='哈希指向输入清单。各对象单列 SHA-256。'+GAP))
    index={}
    for i,row in enumerate(json.loads(data[report].read_bytes()),1):
        model,task,ratio=key=(row['Model'],row['Task'],row['Ratio'])
        assert key not in index and (tag!='cot' or row['n_repeats']==10)
        d=row['Inference_Time_s']
        rec=dict(source_id=SID[tag],summary_id=SID[tag]+'-'+str(i),model=model,task=task,ratio=ratio,
                 n_repeats_reported=row.get('n_repeats'),duration_s=d,N_Samples=row['N_Samples'],
                 cot_tokens=row['Avg_COT_Length'],locator=f'{report} #{i}',eligible_B=False,eligible_R=False)
        assert d>0
        for k in ('GPU','PDU'):
            a,b,c=[row[k+'_Energy_'+unit] for unit in ('J','Wh','mWh')]
            assert min(a,b,c)>0
            err=max(abs(a-3600*b),abs(a-3.6*c))
            assert err<1e-5
            rec.update({k+'_J':a,k+'_Wh':b,k+'_mWh':c,k+'_unit_gap_J':err,k+'_energy_over_duration_W':a/d})
        rec['reported_difference_over_duration_W']=(rec['PDU_J']-rec['GPU_J'])/d
        rec['raw_group_check']='untested'
        index[key]=rec
        tables['summary_audit'].append(rec)
    return index,data


def archive(tables):
    """Audit all filenames and duplicate keys. Only decompress the designated ten pairs."""
    import cotzip5 as z
    path=z.D/'cot.cd'
    md=z.D/'cotZen'
    info=json.loads(md.read_bytes())
    assert info['doi']=='10.5281/zenodo.21476858' and info['metadata']['license']['id']=='cc-by-4.0'
    tables['sources'].append(dict(
        source_id=SID['zen'],study_id='CT',family_id=FAMILY,title='Bruno, Aparicio Pardo & Vandi. '+info['title'],
        version=str(info['id']),doi=info['doi'],url=info['doi_url'],locator='inference_outputs_10runs.zip | compressed/archive_objects.csv',
        accessed='2026-12-20',license='CC BY 4.0',original_unit='W, s',data_level='central directory + extracted sample',
        input_sha256=sha(path),notes='仅中央目录范围哈希，抽样解压核 CRC。选定原始记录派生共同窗与统计量。'+GAP))
    cd=z.Tail(path.read_bytes())
    cd.diff=z.n-path.stat().st_size
    with zipfile.ZipFile(cd) as f:
        objects=f.infolist()
    indexed=defaultdict(dict)
    for obj in objects:
        name=obj.filename
        if not name.endswith(('_gpu.json','_pdu.json','metrics.json','energy_summary.json')):
            continue
        _,model,task,r,*_=name.split('/')
        repeat=int(r.removeprefix('run'))
        ratio=re.search(r'(?:ratio|gamma|TokenSkip/)([0-9.]+)',name)
        if ratio is None:
            assert '/Original/test/' in name
        ratio=float(ratio[1]) if ratio else 1.
        key=model,task,ratio,repeat
        kind='gpu' if name.endswith('_gpu.json') else 'pdu' if name.endswith('_pdu.json') else 'metrics'
        assert kind not in indexed[key]
        indexed[key][kind]=obj
    assert len(indexed)==2000
    keys=sorted(set(k[:3] for k in indexed))
    assert len(keys)==200 and keys[0]==('Llama3.1_8b','boolq',.1)
    sample=[]
    for key in keys:
        rows=[indexed[(*key,r)] for r in range(1,11)]
        assert all(set(v)=={'gpu','pdu','metrics'} for v in rows)
        for v in rows:
            assert v['gpu'].filename[:-8]==v['pdu'].filename[:-8]
        tables['archive_groups'].append(dict(model=key[0],task=key[1],ratio=key[2],
            power_files=20,metadata_files=10,first_path=rows[0]['gpu'].filename,
            repetitions=10,decoded=key==keys[0],verify='directory names + sampled CRC' if key==keys[0] else 'directory names only'))
        if key!=keys[0]:
            continue
        for i,obs in enumerate(rows,1):
            values={}
            for kind,obj in obs.items():
                data=z.load(obj)
                values[kind]=data
                tables['archive_objects'].append(dict(source_id=SID['zen'],repeat=i,kind=kind,path=obj.filename,
                    header_offset=obj.header_offset,compressed_bytes=obj.compress_size,native_bytes=obj.file_size,
                    crc32=f'{obj.CRC:08x}',crc_verified=True,decoded_sha256=hashlib.sha256(
                        json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()))
            assert values['metrics']['n_samples']>0 and values['metrics']['total_inference_time']>0
            sample.append((key,i,obs['gpu'].filename,values))
    return sample,set(keys)


def declared(tables):
    tables['hosts'].append(dict(host_id=HOST,host_proof='同族单台声明，无序列号或 UUID，按最多一台聚类',family_id=FAMILY,
        platform='单服务器，柜级读数',count_unit='rack phase candidate',gpu_sku='NVIDIA RTX A6000',
        installed_gpus=2,physical_gpu_ids='0 visible only',cpu_sku='Intel Xeon Gold 6326',memory_GB=256,
        cooling='GPU 0 温度、风扇百分比',shared_devices='PDU 端口归属不明',
        topology_source='CT-green README L95–98 L115–128 | CT-cot README L107–109 L126–138'))
    for source in ('green','zen'):
        for gpu in (True,False):
            suffix='G0' if gpu else 'PDU'
            rows=[r for r in tables['trace_audit'] if r['source_id']==SID[source]]
            tables['channels'].append(dict(
                source_id=SID[source],channel_id=SID[source]+'-'+suffix,host_id=HOST,
                quantity='power_draw',physical_device_id='index 0, UUID unknown' if gpu else 'unknown',
                meter_kind='nvidia-smi' if gpu else 'SNMP',
                meter_boundary='GPU 0 only' if gpu else 'rack phase candidate',
                native_unit='W',supports_all_devices=False,clock_source='datetime.now local after poll',
                sample_ms=1000*median(row[suffix+'_poll_s'] for row in rows),refresh_ms='unknown',
                resolution='display 0.01 W' if gpu else 'display 1 W',uncertainty='unknown',
                lineage='common/monitor_gpu.py L28–60' if gpu else 'common/monitor_pdu.py L32–58',
                verified=False,gap=GAP))


def trace_details(seq,anchor,prefix,rec,d):
    assert len(seq)>=2
    ts=[(datetime.fromisoformat(a['timestamp'])-anchor).total_seconds() for a in seq]
    dt=[b-a for a,b in pairwise(ts)]
    poll=median(dt)
    pw=[a['power_draw'] for a in seq]
    assert min(dt)>0 and all(isfinite(x) and x>0 for x in pw)
    if prefix=='G0':
        assert all(a['index']==0 and a['name'].strip()=='NVIDIA RTX A6000' and a['power_limit']==300 for a in seq)
        assert all(0<=a[k]<=100 for a in seq for k in TEMPS)
        rec.update(gpu_index=0,power_limit_W=300,gpu_over_cap_readings=sum(x>300 for x in pw),
                   embedded_newline=sum('\n' in a['pstate'] for a in seq),
                   driver='|'.join(sorted({a['driver_version'].strip() for a in seq})))
    change=[t for t,(a,b) in zip(ts[1:],pairwise(pw)) if a!=b]
    interval=median(b-a for a,b in pairwise(change))
    # Reproduce the archive script's independent, sample-truncated trailing integrations.
    tail=[(t,v) for t,v in zip(ts,pw) if ts[-1]-t<=d]
    assert len(tail)>=2
    joules=fsum((b-a)*(v+w)/2 for (a,v),(b,w) in pairwise(tail))
    values=dict(samples=len(ts),poll_s=poll,change_s=interval,max_gap_s=max(dt),long_gaps=sum(x>2*poll for x in dt),
                start_s=ts[0],end_s=ts[-1],min_W=min(pw),max_W=max(pw),tail_J=joules,
                tail_s=tail[-1][0]-tail[0][0],repeated_fraction=1-len(change)/(len(ts)-1))
    rec.update({prefix+'_'+k:v for k,v in values.items()})
    return ts,segments([(t,x,'ok') for t,x in zip(ts,pw)],'instant_W',2*poll)


def combine(pdu,gpu,a,b,p_shift=0,g_shift=0):
    """Use two slots of the shared integrator for a diagnostic subtraction only."""
    def offset(s,delta):
        return [(u+delta,v+delta,x,y) for u,v,x,y in s] if delta else s
    stats,masks,parts=align({'N':[offset(pdu,p_shift)],'G':[offset(gpu,g_shift)]},a,b)
    runs=[]
    for u,v,p,g,_ in parts:
        if p is None or g is None:
            continue
        if not runs or runs[-1][1]!=u:
            runs.append([u,v,0.,0.,0])
        cur=runs[-1]
        cur[1]=v
        cur[2]+=(v-u)*p
        cur[3]+=(v-u)*g
        cur[4]+=1
    assert runs and sum(r[-1] for r in runs)==len(masks['NG'])
    w=dict(valid_X_s=stats['valid_NG_s'],coverage_X=stats['coverage_NG'],rack_W=stats['N_NG_W'],
           G0_W=stats['G_NG_W'],X_W=stats['B_NG_W'],negative_X_s=stats['negative_s_NG'],
           X_Wh=stats['B_NG_Wh'],mask_count=len(runs))
    w.update({'pass_X_'+str(q):w['coverage_X']+1e-12>=q/100 for q in (90,95,99)})
    return w,runs



def describe(machine,source,repeat,key,trace_root,runtime,summary,raw,tables):
    model,task,ratio=key
    sid=SID[source]
    dpid='CT-'+('-'.join(map(str,key)))
    if not any(r['deployment_id']==dpid for r in tables['deployments']):
        tables['deployments'].append(dict(
            deployment_id=dpid,host_id=HOST,model=model,service_mode='offline',task=task,
            TP='1 vs 2 未决' if model.endswith('14b') else '单卡声明',
            active_gpu_ids='未提供 UUID 或可见设备表',inactive_gpu_states='未测',
            length_policy='TokenSkip ratio '+str(ratio) if ratio<1 else 'Original 1.0',
            evidence='CT-green README L95–98 L125–126 | CT-cot README L136–137 | CT-cot plots/README L38–47',
            background='未知',power_cap_W=300,cap_scope='仅索引 0 读数'))
    gpu,pdu=raw['gpu'],raw['pdu']
    anchor=min(datetime.fromisoformat(seq[-1]['timestamp']) for seq in (gpu,pdu))
    assert anchor.tzinfo is None
    stamp=lambda t:(anchor+timedelta(seconds=t)).isoformat(timespec='microseconds')
    rec=dict(window_id=machine,source_id=sid,model=model,task=task,ratio=ratio,repeat=repeat,
             duration_s=runtime,summary_id=summary['summary_id'],local_anchor=stamp(0),
             raw_gpu=trace_root,raw_pdu=trace_root[:-8]+'pdu.json')
    gt,g=trace_details(gpu,anchor,'G0',rec,runtime)
    pt,p=trace_details(pdu,anchor,'PDU',rec,runtime)
    rec.update(local_recording_start=stamp(min(gt[0],pt[0])),local_recording_end=stamp(max(gt[-1],pt[-1])),
               gpu_minus_pdu_end_s=gt[-1]-pt[-1],
               independent_tail_difference_W=(rec['PDU_tail_J']-rec['G0_tail_J'])/runtime)
    tables['trace_audit'].append(rec)
    if source=='green':
        summary.update(raw_group_check='reintegrated single trace')
        assert abs(rec['PDU_tail_J']-summary['PDU_J'])<1e-6 and abs(rec['G0_tail_J']-summary['GPU_J'])<1e-6
        summary.update(raw_PDU_mean_J=rec['PDU_tail_J'],raw_GPU_mean_J=rec['G0_tail_J'],raw_duration_mean_s=runtime)
        tables['thermal_scan'].extend(scan(machine,gpu,gt,rec['G0_poll_s']))
    else:
        assert raw['metrics']['n_samples']==summary['N_Samples']
        rec.update(n_samples=raw['metrics']['n_samples'],cot_tokens=raw['metrics']['avg_cot_length'])
    variants=[('joint_tail',-runtime,0,0,0),('trim10',-.9*runtime,-.1*runtime,0,0)]
    for k in ('poll','change'):
        for who in ('PDU','G0'):
            for sign in (-1,1):
                shift=sign*rec[who+'_'+k+'_s']
                variants.append((f'{who}_{k}_{sign:+}',-runtime,0,
                                 shift if who=='PDU' else 0,shift if who=='G0' else 0))
    for name,a,b,p_shift,g_shift in variants:
        w,runs=combine(p,g,a,b,p_shift,g_shift)
        mask=machine+'_'+name
        for i,(u,v,q,z,n) in enumerate(runs,1):
            tables['masks'].append(dict(window_id=machine,mask_X=mask,span=i,from_anchor_s=u,to_anchor_s=v,
                                        seconds=v-u,rack_J=q,G0_J=z,intervals=n))
        if name=='joint_tail':
            base=w['X_W']
            assert min(gt[-1],pt[-1])==0
            shown=.505
            assert all(abs(t['power_draw']-round(t['power_draw'],digits))<1e-6
                       for seq,digits in ((gpu,2),(pdu,0)) for t in seq)
            tables['windows'].append(dict(
                window_id=machine,source_id=sid,family_id=FAMILY,host_id=HOST,deployment_id=dpid,
                session_id='',run_id=machine,block_id=dpid,state='offline_tail_X',duration_s=runtime,
                channel_ids=sid+'-G0|'+sid+'-PDU',evidence_grade='X_partial',eligible_B=False,eligible_R=False,
                exclusion=GAP,raw_locator=rec['raw_gpu']+' | '+rec['raw_pdu'],model=model,task=task,ratio=ratio,
                repeat=repeat,summary_id=summary['summary_id'],mask_X=mask,local_start=stamp(a),local_end=stamp(b),
                joint_minus_independent_W=base-rec['independent_tail_difference_W'],**w))
            for label,bound in [('half_display',shown),('assume_each_1pct',.01*(w['rack_W']+w['G0_W'])),
                                ('assume_each_5pct',.05*(w['rack_W']+w['G0_W']))]:
                tables['uncertainty'].append(dict(window_id=machine,scenario=label,halfwidth_W=bound,
                                                  X_W=base,low_W=base-bound,high_W=base+bound))
        tables['sensitivity'].append(dict(window_id=machine,source_id=sid,variant=name,mask_X=mask,
            duration_s=b-a,pdu_shift_s=p_shift,gpu_shift_s=g_shift,change_W=w['X_W']-base,**w))


def scan(wid,data,times,poll):
    """Local 3-second changes. No interpolation or replication of observations."""
    breaks=[0]
    for a,b in pairwise(times):
        breaks.append(breaks[-1]+(b-a>2*poll))
    def nearest(t):
        j=bisect_left(times,t)
        if j==len(times) or j==0:
            return None
        if t-times[j-1]<times[j]-t:
            j-=1
        return j if abs(t-times[j])<=.5*poll+.05 else None
    x=[]
    y={k:{lag:[] for lag in LAGS} for k in TEMPS}
    offsets=sorted(set(LAGS)|{v+3 for v in LAGS})
    for i,t in enumerate(times):
        # Demand full support through the last response, including intervening edges.
        if t+offsets[-1]>times[-1]:
            break
        js={u:nearest(t+u) for u in offsets if u}
        js[0]=i
        if None in js.values() or breaks[i]!=breaks[js[offsets[-1]]]:
            continue
        x.append(data[js[3]]['power_draw']-data[i]['power_draw'])
        for k in TEMPS:
            for lag in LAGS:
                y[k][lag].append(data[js[lag+3]][k]-data[js[lag]][k])
    assert len(x)>=3
    for k in TEMPS:
        output=[]
        for lag in LAGS:
            response=y[k][lag]
            try:
                r=correlation(x,response)
            except StatisticsError:
                r=None
            rec=dict(window_id=wid,sensor=k,lag_s=lag,positions=len(x),r=r,raw_start=data[0]['timestamp'],
                     raw_end=data[-1]['timestamp'],raw_min=min(a[k] for a in data),raw_max=max(a[k] for a in data))
            for sign,name in ((1,'up'),(-1,'down')):
                obs=[b for a,b in zip(x,response) if sign*a>=50]
                rec[name+'_n']=len(obs)
                rec[name+'_mean']=mean(obs) if obs else None
            output.append(rec)
        # Require correlation estimable at every lag to keep the population invariant.
        complete=all(row['r'] is not None for row in output)
        for row in output:
            yield dict(row,complete=complete)


def thermal(tables):
    parts=sorted((r for r in tables['trace_audit'] if r['source_id']==SID['green']),
                 key=lambda r:r['local_recording_start'])
    cut=parts[len(parts)//2]['local_recording_start']
    split={r['window_id']:'test' if r['local_recording_start']>=cut else
           ('train' if r['local_recording_end']<cut else 'purged') for r in parts}
    by=defaultdict(list)
    for r in tables['thermal_scan']:
        r['split']=split[r['window_id']]
        by[r['sensor'],r['split'],r['lag_s']].append(r)
    for sensor in TEMPS:
        def avg(which,lag):
            return mean(r['r'] for r in by[sensor,which,lag] if r['complete'])
        opt=max(LAGS,key=lambda lag:avg('train',lag))
        for which in ('train','test'):
            for lag in (LAGS if which=='train' else sorted({0,opt})):
                rows=by[sensor,which,lag]
                rec=dict(sensor=sensor,split=which,lag_s=lag,selected=lag==opt,raw_runs=len(rows),
                         covered_runs=sum(r['complete'] for r in rows),r_mean=avg(which,lag),cut_local=cut)
                for name in ('up','down'):
                    obs=[r[name+'_mean'] for r in rows if r[name+'_n']]
                    rec.update({name+'_runs':len(obs),name+'_mean':mean(obs) if obs else None,
                        name+'_positions':sum(r[name+'_n'] for r in rows)})
                tables['thermal_validation'].append(rec)


def register(tables):
    green,g=audit_git('green',tables)
    cot,_=audit_git('cot',tables)
    sample,keys=archive(tables)
    assert len(green)==248 and len(cot)==200 and set(cot)==keys and keys<=set(green)
    keys1=set()
    seq=0
    for name in sorted(k for k in g if k.endswith('run_gpu.json')):
        _,_,model,task,ratio,file=name.split('/')
        key=model,task,float(ratio.removeprefix('ratio_'))
        assert key not in keys1
        keys1.add(key)
        assert file.startswith(model.split('_')[-1]+'_'+task+'_') and f'ratio{key[2]}_run_' in name
        summary=green[key]
        seq+=1
        describe(f'CT-G{seq:03}','green','unspecified',key,name,summary['duration_s'],summary,
                 dict(gpu=json.loads(g[name].read_bytes()),pdu=json.loads(g[name[:-8]+'pdu.json'].read_bytes())),tables)
    assert seq==160==sum(k.endswith('run_pdu.json') for k in g)
    assert keys1=={k for k in cot if k[1]!='mceval'}
    skey=sample[0][0]
    for key,i,name,data in sample:
        assert key==skey
        describe(f'CT-Z{i:02}','zen',i,key,name,data['metrics']['total_inference_time'],cot[key],data,tables)
    raw=[r for r in tables['trace_audit'] if r['source_id']==SID['zen']]
    assert len(raw)==10
    s=cot[skey]
    s['raw_group_check']='reintegrated 10 repeats'
    for key,col in [('PDU_J','PDU_tail_J'),('GPU_J','G0_tail_J'),('duration_s','duration_s')]:
        z=mean(r[col] for r in raw)
        s['raw_'+key.replace('_','_mean_')]=z
        assert abs(s[key]-z)<1e-6,(key,s[key],z)
    for key in sorted(keys):
        a,b=green[key],cot[key]
        tables['summary_comparison'].append(dict(
            model=key[0],task=key[1],ratio=key[2],green_id=a['summary_id'],cot_id=b['summary_id'],
            delta_samples=b['N_Samples']-a['N_Samples'],delta_cot_tokens=b['cot_tokens']-a['cot_tokens'],
            delta_duration_s=b['duration_s']-a['duration_s'],
            delta_difference_W=b['reported_difference_over_duration_W']-a['reported_difference_over_duration_W'],
            scope='版本描述差，禁止作为同档重复'))
    declared(tables)
    thermal(tables)


def verify():
    """Public, cache-independent arithmetic and eligibility checks."""
    windows=read(BASE+'windows.csv')
    ids={r['window_id'] for r in windows}
    assert len(ids)==len(windows)==170 and len(read(BASE+'pairs.csv'))==0
    addr={r['deployment_id'] for r in read(BASE+'deployments.csv')}
    assert len(addr)==160
    blocks=defaultdict(list)
    for r in read(BASE+'masks.csv'):
        blocks[r['mask_X']].append(r)
    assert len(blocks)==1700
    for r in windows+read(BASE+'sensitivity.csv'):
        parts=blocks[r['mask_X']]
        assert parts and all(q['window_id']==r['window_id'] in ids for q in parts)
        seconds=sum(float(q['to_anchor_s'])-float(q['from_anchor_s']) for q in parts)
        assert all(float(a['to_anchor_s'])<float(b['from_anchor_s']) for a,b in pairwise(parts))
        assert abs(seconds-float(r['valid_X_s']))<1e-7
        assert abs(seconds/float(r['duration_s'])-float(r['coverage_X']))<1e-9
        power=[sum(float(q[k+'_J']) for q in parts)/seconds for k in ('rack','G0')]
        assert abs(power[0]-power[1]-float(r['X_W']))<1e-7
        for k in (90,95,99):
            assert (float(r['coverage_X'])+1e-12>=k/100)==(r['pass_X_'+str(k)]=='True')
        if 'eligible_B' in r:
            assert r['deployment_id'] in addr and r['eligible_B']==r['eligible_R']=='False'
            assert not any(r[k] for k in ('N_NG_W','G_NG_W','B_NG_W','R_NGC_W','C_NGC_W'))
    index=defaultdict(list)
    for t in read(BASE+'trace_audit.csv'):
        index[t['summary_id']].append(t)
    assert Counter(map(len,index.values()))=={1:160,10:1}
    for r in read(BASE+'summary_audit.csv'):
        for end,col in (('GPU','G0_tail_J'),('PDU','PDU_tail_J')):
            j=float(r[end+'_J'])
            assert abs(j-3600*float(r[end+'_Wh']))<1e-5 and abs(j-3.6*float(r[end+'_mWh']))<1e-5
            if r['summary_id'] in index:
                assert abs(mean(float(t[col]) for t in index[r['summary_id']])-j)<1e-6
    assert len(read(BASE+'archive_groups.csv'))==200 and len(read(BASE+'archive_objects.csv'))==30
    raw=read(BASE+'thermal_scan.csv')
    results=read(BASE+'thermal_validation.csv')
    for k in TEMPS:
        tr=[r for r in raw if r['sensor']==k and r['split']=='train']
        te=[r for r in raw if r['sensor']==k and r['split']=='test']
        assert max(r['raw_end'] for r in tr)<min(r['raw_start'] for r in te)
        best=max(LAGS,key=lambda l:mean(float(r['r']) for r in tr if int(r['lag_s'])==l and r['complete']=='True'))
        for r in results:
            if r['sensor']==k and r['split']=='test':
                lag=int(r['lag_s'])
                assert lag in {0,best} and (r['selected']=='True')==(lag==best)
                assert abs(mean(float(t['r']) for t in te if int(t['lag_s'])==lag and t['complete']=='True')-float(r['r_mean']))<1e-9
    print('CompressedCoT OK: 170 X-only windows, no B/R, 1700 masks, 160+1 summary groups, thermal holdout.')


def produce():
    tables=defaultdict(list)
    register(tables)
    for name in TEMPLATE:
        out(BASE+name+'.csv',tables[name],header(name))
    for name,rows in tables.items():
        if name not in TEMPLATE:
            out(BASE+name+'.csv',rows)
    print({k:len(v) for k,v in tables.items()})


if __name__=='__main__':
    if '--check' not in sys.argv:
        produce()
    verify()
