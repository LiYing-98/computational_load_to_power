"""No names exported. Parse only the targeted partition of a public scheduler archive."""
from common import *
from collections import defaultdict,Counter
import zipfile,struct
import pyarrow.parquet as pq
from zoneinfo import ZoneInfo
from datetime import datetime as dt, timezone
import numpy as np
JOBURL='https://data.nlr.gov/system/files/302/1773544299-esif.hpc.kestrel.job-anon.zip'
raw=R/'CPU/step2/01_data/raw/dataset.zip'
fields='job_id array_pos array_range submit_time start_time end_time partition state_simple nodes_req nodes_used nodelist gpus_requested gpu_nodes_occupied consumed_energy_joules consumed_energy_raw_joules consumed_energy_raw_watt_hours shared_job_count nodes_shared jobs_shared cpu_energy_tdp_estimated_used_watt_hours'.split()
def source():
    d=B/'.runtime'
    one=d/'302_202509_first.part';two=d/'302_202509_end.part'
    if (d/'302_202509.part').exists():
        part=(d/'302_202509.part').read_bytes()
        if one.exists() and two.exists():
            a=one.read_bytes();b=two.read_bytes()
            assert part[:len(a)]==a and len(a)+len(b)>len(part) and part[-len(b):]==b
    elif one.exists() and two.exists():
        delta=715500000-705656206;a=one.read_bytes();b=two.read_bytes()
        assert len(a)>delta and a[delta:]==b[:len(a)-delta]
        part=a[:delta]+b
    else:
        part=(d/'302_by_range.bin').read_bytes()
    assert sha(part)=='bdcc49067c8dcfb0f932982ac76ad49357e7a18e958f3f4548c8d55867ad43cd'
    with zipfile.ZipFile(io.BytesIO(part))as z:
        i,=[u for u in z.infolist()if u.filename.endswith('kestrel_jobs_202509_0.parquet')]
        assert i.header_offset==0 and i.file_size==31589358 and i.compress_size==25475314
        b=z.read(i)
        assert sha(b)=='237b6f26ecc8eedd91d0d4ce9a9bb1134ecd53dfeee042836080830e7240ef87'
    data=pq.read_table(io.BytesIO(b),columns=fields)
    return data,dict(url=JOBURL,range_bytes=[705656206,731139557],size=len(part),archive_size=731139558,
        sha256_range=sha(part),member=i.filename,sha256_member=sha(b),crc32=f'{i.CRC:08x}',rows=data.num_rows,
        filtered_fields=fields,schema=[str(x)for x in data.schema],note='no identifying user fields loaded or retained; keep DOE/NLR/ALLIANCE notice')
def get_groups():
    a=rows(K/'inputs/targets.csv')
    allg=rows(F/'Training/step5/audit/groups.csv')
    d={r['run_id']:r for r in allg};priority={r['run_id']:int(r['priority'])for r in a}
    assert len(d)==len(allg)==46 and len(a)==16
    for t in a:assert all(d[t['run_id']][k]==t[k] for k in t if k in d)
    order=[d[u['run_id']]for u in a]+[x for x in allg if x['run_id'] not in priority]
    assert all(int(x['node_count'])==1 for x in order[:5]) and all(int(x['node_count'])==2 for x in order[5:16])
    return order
def group(x):
    n=int(x['node_count']);return ('single_' if n==1 else 'double_' if n==2 else 'multi_')+x['business']
def decode(g):
    a=rows(T/'step1/.runtime/nlr/index.csv');by={x['file_hash']:x for x in a}
    assert len(by)==len(a)==598
    links={};names=defaultdict(set);reverse={}
    with zipfile.ZipFile(raw) as z:
        for item in z.infolist():
            if not ('/training_' in item.filename and item.filename.endswith('.log')):continue
            digest=sha(z.read(item))
            x=by.pop(digest);h=item.filename.split('_node_')[-1][:-4];alias=x['host_id']
            assert '_slurmid_'+x['job_id']+'_node_' in item.filename
            assert links.setdefault(h,alias)==alias and reverse.setdefault(alias,h)==h
            names[int(x['job_id']),x['channel']].add(h)
        m=z.read('01_aggregated_datasets/training/metadata.csv')
        ref=rows(T/'step1/sources/nlr_artifacts.csv')
        assert sha(m)==next(u['sha256']for u in ref if u['member'].endswith('training/metadata.csv'))
        meta=list(csv.DictReader(io.StringIO(m.decode('utf-8-sig'))));meta={x['slurmid']:x for x in meta}
    assert not by and len(links)==len(reverse)==62 and len(meta)==41
    for x in g:
        s=x['session'];k=int(s)
        assert names[k,'nvml']==names[k,'rapl'] and {links[n]for n in names[k,'nvml']}==set(x['host_set'].split('|'))
        assert (s in meta)==(x['metadata']=='matched')
    return names
def iso(st):return dt.fromisoformat(st)
def load():
    allg=get_groups();names=decode(allg)
    d,meta=source();targets={int(x['session']) for x in allg}
    import pyarrow.compute as pc,pyarrow as pa
    m=d.filter(pc.is_in(d['job_id'],value_set=pa.array(sorted(targets)))).to_pylist()
    by=defaultdict(list)
    for r in m:by[r['job_id']].append(r)
    assert len(m)==len(by)==len(targets)==46
    hosts=set().union(*(names[j,'nvml']for j in targets))
    overlaps=defaultdict(list);bad=Counter()
    partial=d.select(['job_id','start_time','end_time','nodelist'])
    for batch in partial.to_batches(max_chunksize=25000):
        for e in batch.to_pylist():
            for h in (e['nodelist']or []):
                if h not in hosts:continue
                if e['start_time'] and e['end_time'] and e['start_time']<e['end_time']:
                    overlaps[h].append((e['job_id'],e['start_time'],e['end_time']))
                else:bad[h]+=1
    out=[]
    for ix,x in enumerate(allg):
        j=int(x['session']);u=by[j][0]
        st,en=u['start_time'],u['end_time'];hs=u['nodelist'];n=int(x['node_count'])
        assert len(hs)==len(set(hs))==n and set(hs)==names[j,'nvml']
        assert u['partition']=='gpu-h100' and u['nodes_used']==n and u['gpus_requested']==n*4
        extra={(j2,h)for h in hs for j2,l,r in overlaps[h] if j!=j2 and st<r and en>l}
        shared=u['shared_job_count']
        assert all(u[k]is None for k in ['shared_job_count','nodes_shared','jobs_shared','array_pos','array_range']) and u['gpu_nodes_occupied']==n
        a=iso(x['start_local']);b=iso(x['end_local']);tz=ZoneInfo('America/Denver')
        l=a.replace(tzinfo=tz);r=b.replace(tzinfo=tz)
        start=(l-st).total_seconds();end=(r-en).total_seconds()
        cnt=u['consumed_energy_raw_joules'];wh=u['consumed_energy_raw_watt_hours']
        assert cnt is None and wh is None and not u['consumed_energy_joules'].strip()
        out.append(dict(order=ix+1,priority=1 if ix<5 else 2 if ix<16 else 3,run_id=x['run_id'],attempt=x['attempt'],session=x['session'],group_id=group(x),business=x['business'],metadata_312=x['metadata'],job_id_matches=len(by[j]),state=u['state_simple'],partition=u['partition'],hosts=n,nodes_requested=u['nodes_req'],gpu_requested=u['gpus_requested'],gpu_nodes_occupied=u['gpu_nodes_occupied'],host_set_equal=True,stream_count=n*2,
            shared_job_count=shared,shared_field_present=shared is not None,other_jobs_positive_intersection=len(set(j2 for j2,h in extra)),host_job_intersections=len(extra),undated_or_nonpositive_same_hosts=sum(bad[h] for h in hs),exclusive_verified=False,
            scheduler_start_utc=st.astimezone(timezone.utc).isoformat(),scheduler_end_utc=en.astimezone(timezone.utc).isoformat(),
            stream_anchor_local=x['start_local'],stream_end_local=x['end_local'],Denver_start_minus_slurm_s=start,Denver_end_minus_slurm_s=end,UTC_start_minus_slurm_s=(a.replace(tzinfo=timezone.utc)-st).total_seconds(),
            exact_interval=False,submit_utc=u['submit_time'].isoformat(),array_fields_present=False,shared_lists_present=False,offset_if_fixed_MST_s=(a.replace(tzinfo=timezone(datetime.timedelta(hours=-7)))-st).total_seconds(),attempt_in_302='not reported',asset='node code agreement only',clock='Denver consistent, not certified',all_inlets='unverified',consumed_energy_raw_J=cnt,raw_Wh=wh,formatted_nonblank=False,
            TDP_estimate_present=u['cpu_energy_tdp_estimated_used_watt_hours'] is not None,eligible_N=False,eligible_energy=False,reason='parent only; no raw joules; no synchronized branch meter; no equality of boundaries'))
    table('results/jobs.csv',out)
    near=[]
    for i,p in enumerate(allg[:5]):
        for r in allg[i+1:5]:
            near.append(dict(left=p['run_id'],right=r['run_id'],between_anchor_s=abs((iso(p['start_local'])-iso(r['start_local'])).total_seconds()),same_node_list=p['host_set']==r['host_set'],key='session + complete allocation only'))
    table('audit/anchor_pairs.csv',near)
    assert sum(x['between_anchor_s']<.1 for x in near)==6
    assert all(x['Denver_start_minus_slurm_s']>0 and x['Denver_end_minus_slurm_s']>0 for x in out)
    z=d.select(['job_id','partition','consumed_energy_raw_joules','consumed_energy_raw_watt_hours','gpus_requested','state_simple','start_time','shared_job_count']).to_pandas()
    gpu=z[z.partition=='gpu-h100']
    diag=[]
    for tag,s in [('September',z),('gpu-h100',gpu),('gpu-h100 completed',gpu[gpu.state_simple=='COMPLETED']),('gpu-h100 target dates',gpu[gpu.start_time.dt.tz_convert('America/Denver').dt.day.isin([19,20])]),('46 sessions',z[z.job_id.isin(targets)])]:
        a=s.consumed_energy_raw_joules;w=s.consumed_energy_raw_watt_hours
        diag.append(dict(scope=tag,records=len(s),distinct_job_id=s.job_id.nunique(),present=a.count(),missing=a.isna().sum(),zero=(a==0).sum(),positive=(a>0).sum(),negative=(a<0).sum(),raw_Wh_nonempty=w.count(),max_Wh_difference=(a/3600-w).abs().max()if a.count() else None,shared_nonempty=s.shared_job_count.count()))
    table('audit/month_control.csv',diag)
    meta.update(source_312_sha256=sha(raw),original_ids_verified=598,unique_aliases=len(hosts),code_match=sum(x['host_set_equal']for x in out),
        states=Counter(x['state']for x in out),concurrent_other=sum(x['other_jobs_positive_intersection']>0 for x in out),clock_offsets={a:[min(x[a]for x in out),max(x[a]for x in out)]for a in ('Denver_start_minus_slurm_s','Denver_end_minus_slurm_s','UTC_start_minus_slurm_s')})
    save('audit/jobs.json',meta)
    print(meta['states'],meta['concurrent_other'],meta['clock_offsets'])
if __name__=='__main__':load()
