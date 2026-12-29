"""Non-destructive, standard-library preflight for JP-annual-1.0. No scheduling or power inference.
Supports the v1 fixed-size, host-exclusive training vs inference pools; no intra-job resizing.
A power catalogue, site applicability and actual model support are separate checks.
"""
from datetime import datetime,timedelta
from decimal import Decimal as D, getcontext
from collections import defaultdict
from pathlib import Path
import csv,json,sys
getcontext().prec=64

def require(ok,*args):
    if not ok:raise ValueError(' '.join(map(str,args)))
COLUMNS={
    'card_states':['host_id', 'slot', 'start', 'end', 'state', 'power_key'],
    'host_states':['host_id', 'start', 'end', 'state', 'source'],
    'hosts':['host_id', 'hardware_id', 'gpu_model', 'installed_gpus', 'cpu_model', 'sockets', 'cooling', 'power_profile_id'],
    'inference_groups':['group_id', 'deployment_id', 'service_id', 'pool_mode', 'model_path', 'ref_id', 'features_key', 'instances', 'cards_per_instance', 'start', 'end'],
    'inference_load':['group_id', 'start', 'duration_s', 'rho_online_exec', 'rho_batch_exec', 'rho_exec'],
    'inference_slots':['group_id', 'instance_id', 'host_id', 'slot'],
    'training_jobs':['job_id', 'template_id', 'template_source', 'submit', 'start', 'end', 'allocated_gpus', 'source_nodes', 'source_gpus_per_node', 'sampled_duration_s'],
    'training_slots':['job_id', 'host_id', 'slot', 'start', 'end'],
}
def table(f, *, business=False):
    with f.open(encoding='utf-8-sig',newline='') as s:
        rd=csv.DictReader(s,strict=True)
        require(rd.fieldnames and len(set(rd.fieldnames))==len(rd.fieldnames),f,'header')
        if business and f.stem in COLUMNS:require(set(COLUMNS[f.stem])<=set(rd.fieldnames),f,'missing columns')
        rows=list(rd)
    require(all(None not in r and None not in r.values() for r in rows),f,'ragged')
    return rows
def date(x):
    t=datetime.fromisoformat(x)
    require(t.utcoffset()==timedelta(hours=8) and not t.microsecond and t.isoformat(timespec='seconds')==x,'clock',x)
    return t
def positive(x):
    v=int(x);require(v>0,'expected positive integer',x);return v
def index(rows,k):
    d={r[k]:r for r in rows};require(len(d)==len(rows) and all(t.strip() for t in d),'empty or duplicate',k);return d
def seq(spans,a,b,k):
    cur=a
    for l,r in sorted(spans):
        require(cur==l and l<r<=b,'gap/overlap',k,l,r)
        cur=r
    require(cur==b,'incomplete',k,cur,b)
def span(row):
    a=date(row['start'])
    b=date(row['end']) if 'end'in row else a+timedelta(seconds=positive(row['duration_s']))
    require(a<b,'nonpositive span',row)
    return a,b
def check(folder):
    folder=Path(folder)
    m=json.loads((folder/'manifest.json').read_text(encoding='utf-8-sig'))
    a,b=span(m)
    require(m['schema_version']=='JP-annual-1.0' and m['timezone']=='Asia/Shanghai' and m['window_s']==900,'version/timezone/window')
    require(all(not (t.second or t.minute%15) for t in (a,b)),'report alignment')
    require(m['scenario_id'] and m['site_id'] and m['layout_version'],'manifest IDs')
    require(m['mode']=='planning' and m['policy_version']=='JP-rho-1' and
            all(m[k] for k in ['source','resolution_note','facility_id','business_version']),'incomplete manifest')
    def read(n):return table(folder/(n+'.csv'),business=True)
    def trim(r):
        x,y=span(r);l,u=max(x,a),min(y,b)
        require(l<u,'outside run',r);return l,u
    hosts=index(read('hosts'),'host_id')
    require(hosts,'no inventory')
    hs=defaultdict(list);slots=defaultdict(list);use=defaultdict(list)
    def add(h,k,l,r,kind,job=''):
        require(h in hosts and 0<=k<int(hosts[h]['installed_gpus']),'invalid slot',h,k)
        use[h,k].append((l,r,kind,job))
    for h,x in hosts.items():
        positive(x['installed_gpus']);positive(x['sockets'])
        require(all(x[k] for k in ('hardware_id','gpu_model','cooling','power_profile_id')),'host identity',h)
    for r in read('host_states'):
        h=r['host_id'];l,u=trim(r)
        require(h in hosts and r['source'] and r['state'] in ['inference','training','idle','standby','off'],'host state',h,r)
        hs[h].append((l,u,r['state']))
    for h in hosts:
        seq([(l,r) for l,r,s in hs[h]],a,b,h)
        hs[h].sort()
    groups=index(read('inference_groups'),'group_id')
    members=defaultdict(lambda:defaultdict(list))
    for g,r in groups.items():
        trim(r)
        require(r['pool_mode'] in ('shared','online_only','batch_only') and r['deployment_id'] and r['service_id'],'pool',g)
        require(r['ref_id'] and ((r['model_path']=='frozen' and not r['features_key']) or
                (r['model_path']=='artifact' and r['features_key'])),'model identity',g)
    for r in read('inference_slots'):
        g,i,h=r['group_id'],r['instance_id'],r['host_id']
        require(g in groups and i.strip(),'group, instance',g,i)
        l,u=trim(groups[g]);k=int(r['slot'])
        add(h,k,l,u,'inference');members[g][i].append((h,k))
    for g,r in groups.items():
        require(len(members[g])==positive(r['instances']),'instance count',g)
        require(len({hosts[h]['gpu_model'] for ids in members[g].values() for h,k in ids})==1,'mixed group',g)
        for i,x in members[g].items():
            require(len(set(x))==len(x)==positive(r['cards_per_instance']) and len({h for h,k in x})==1,'instance layout',g,i)
    loads=defaultdict(list)
    for r in read('inference_load'):
        g=r['group_id'];require(g in groups,'no group',g);loads[g].append(trim(r))
        x,y,z=(D(r[k]) for k in ('rho_online_exec','rho_batch_exec','rho_exec'))
        require(all(v.is_finite() and 0<=v<=1 for v in (x,y,z)) and x+y<=1 and abs(x+y-z)<=D('1e-12')
                and (x+y==0)==(z==0) and (x+y==1)==(z==1),'rho',g,r['start'])
        mode=groups[g]['pool_mode']
        require((mode!='online_only' or not y) and (mode!='batch_only' or not x),'pool conflict',g)
    for g,r in groups.items():seq(loads[g],*trim(r),g)
    jobs=index(read('training_jobs'),'job_id')
    alloc=defaultdict(lambda:defaultdict(int))
    for j,x in jobs.items():
        require(x['template_id'] and x['template_source'] and date(x['submit'])<=date(x['start']),'job',j)
        trim(x);positive(x['allocated_gpus'])
    for r in read('training_slots'):
        h,j,k=r['host_id'],r['job_id'],int(r['slot'])
        require(j in jobs,'unknown job',j)
        l,u=span(r);ja,jb=span(jobs[j]);require(ja<=l<u<=jb,'outside job',j)
        l,u=trim(r);add(h,k,l,u,'training',j);alloc[j][l]+=1;alloc[j][u]-=1
    for j,x in jobs.items():
        l,u=trim(x);events=alloc[j];events[l]+=0;events[u]+=0;count=0
        for t in sorted(events):
            count+=events[t]
            require(count==(0 if t==u else int(x['allocated_gpus'])),'job GPU count',j,t,count)
    path=folder/'card_states.csv'
    for r in (table(path,business=True) if path.is_file() else []):
        require(r['state'] in ('bare','resident','inactive') and r['power_key'],'card state',r)
        add(r['host_id'],int(r['slot']),*trim(r),'card')
    for h,x in hosts.items():
        job_sets=defaultdict(lambda:defaultdict(int))
        active_spans=[]
        for k in range(int(x['installed_gpus'])):
            periods=sorted(use[h,k])
            for l,u,state in hs[h]:
                if state in ('off','idle','standby'):periods.append((l,u,'whole',''))
            periods.sort();seq([(l,u) for l,u,_,_ in periods],a,b,(h,k))
            idx=0
            for l,u,kind,j in periods:
                while hs[h][idx][1]<=l:idx+=1
                c=idx
                while c<len(hs[h]) and hs[h][c][0]<u:
                    state=hs[h][c][2]
                    require((kind=='whole' and state in ('off','idle','standby')) or
                            (state in ('inference','training') and kind in ('card',state)),'ownership',h,k,l)
                    c+=1
                if kind in ('inference','training'):active_spans.append((l,u))
                if kind=='training':
                    job_sets[l][j]+=1;job_sets[u][j]-=1
        covered=sorted(active_spans+[(l,u) for l,u,s in hs[h] if s in ('idle','off','standby')])
        cursor=a
        for l,u in covered:
            require(l<=cursor,'active host without active slot',h,cursor)
            cursor=max(cursor,u)
        require(cursor==b,'active host without active slot',h,cursor)
        active={}
        for l,ev in sorted(job_sets.items()):
            for j,delta in ev.items():
                active[j]=active.get(j,0)+delta
                if active[j]==0:del active[j]
            require(len(active)<=1,'mixed jobs on one host',h,l)
    return dict(scenario_id=m['scenario_id'],hosts=len(hosts),groups=len(groups),rho_rows=sum(map(len,loads.values())),jobs=len(jobs),
                windows=int((b-a).total_seconds()/900),scope='structure_only')
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('python check_business.py PATH_TO_BUSINESS')
    print(json.dumps(check(sys.argv[1]),ensure_ascii=False))
