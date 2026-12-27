"""Conditional natural-time intersection of five exposed jobs. Start times are unzoned logger civil times."""
from lib import *
from raw_audit import parse,masks,binned
import datetime as dt, zipfile,re
def pull(repo):
    inp=read('tests/raw.json')['inputs'];folder=repo/'CPU/step2/01_data/raw';index=repo/'Training/step1/.runtime/nlr/index.csv'
    raw=folder/'dataset.zip';assert all(sha(x)==inp[x.name]for x in (raw,index))
    lookup={x['file_hash']:x for x in rows(index)}
    ids=sorted(v['run_id']for v in rows('audit/prior_runs.csv')if v['configuration']=='SD-01')
    streams={}
    with zipfile.ZipFile(raw)as z:
        for p in z.namelist():
            m=re.search(r'/training_.*_slurmid_(\d+)_node_(.*)\.log$',p)
            if not m or 'N'+m[1]not in ids:continue
            b=z.read(p);stamp=lookup[hashlib.sha256(b).hexdigest()];k='N'+m[1];ch=stamp['channel']
            assert m[1]==stamp['job_id']and (k,ch)not in streams
            streams[k,ch]=parse(b,ch=='nvml')
    assert len(streams)==10
    first,last,parts=masks(streams);step=900_000_000
    start=(first//step+1)*step;end=start+24*step
    assert end<=last
    fmt=lambda us:(dt.datetime(1970,1,1)+dt.timedelta(microseconds=us)).isoformat()
    grid=[];mask=[]
    for left,right in parts:
        a,b=max(left,start),min(right,end)
        if b>a:mask.append(dict(from_us=a-start,to_us=b-start))
    for i,nom,s,hash0,values in binned(parts,start,end,step,streams):
        assert nom==step and s>=855000000
        for job in ids:
            g=values[job,'nvml'];c=values[job,'rapl']
            grid.append(dict(run_id=job,step=i,logger_civil=fmt(start+i*step),valid_us=s,G_W=g,Cp_W=c,mask=hash0,
                clock_assumption='日志同一民用钟未证，5台十通道共同有效区间',certified=False))
    save('audit/coincidence.csv',grid);save('audit/coincidence_mask.csv',mask)
    print('assumed logger',fmt(first),fmt(start),fmt(end),fmt(last),len(grid),len(mask))
if __name__=='__main__':pull(Path(sys.argv[1]))
