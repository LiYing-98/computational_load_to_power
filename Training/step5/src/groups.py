"""Split design. The metadata for fold construction must not contain a target response."""
from common import *
from datetime import timedelta
SCHEMES=('leave','prior','disjoint','prior_disjoint','size','prior_size','readable','platform')
def reasons(t,h,scheme):
    if scheme not in (*SCHEMES,'readable_prior_disjoint','strict_edges'):raise ValueError(scheme)
    z=[]
    if t['group']==h['group']:z.append('same_group')
    if t.get('platform')!=h.get('platform') or t.get('domain')!=h.get('domain'):z.append('domain_or_platform')
    if scheme=='platform' and t.get('platform')==h.get('platform'):z.append('held_platform')
    if scheme in ('prior','prior_size','prior_disjoint','readable','readable_prior_disjoint','strict_edges'):
        e=h.get('latest',h['ends']) if scheme=='strict_edges' else h['ends']
        s=t.get('earliest',t['starts']) if scheme=='strict_edges' else t['starts']
        if e is None or s is None or not h.get('clock_ok',True) or not t.get('clock_ok',True):z.append('unknown_clock')
        elif e>=s:z.append('equal_end' if e==s else 'not_earlier')
    if 'disjoint' in scheme:
        if not known(t) or not known(h):z.append('unknown_host')
        elif set(t['hosts'])&set(h['hosts']):z.append('shared_host')
    if scheme in ('size','prior_size') and h['n']==t['n']:z.append('held_size')
    if scheme in ('readable','readable_prior_disjoint'):
        if h.get('readable') is None:z.append('availability_missing')
        elif t.get('starts') is None or h['readable']>t['starts']:z.append('not_yet_readable')
    return z
def known(z):
    a=z.get('hosts')
    return bool(a and len(a)==len(set(a))==z.get('n',len(a)) and all(isinstance(x,str) and x.strip() for x in a))
def select(t,history,scheme):
    if len(set(h['id'] for h in history))!=len(history):raise ValueError('duplicate run')
    return sorted(h['id'] for h in history if not reasons(t,h,scheme))
def from_row(a):
    def dt(k):return datetime.fromisoformat(a[k]) if a[k] else None
    return dict(id=a['run_id'],group=a['group_id'],starts=dt('start_local'),ends=dt('end_local'),readable=dt('readable_at'),
        earliest=dt('earliest_stream'),latest=dt('latest_stream'),hosts=a['host_set'].split('|'),n=int(a['node_count']),platform=a['platform'],domain=a['domain'])
def main():
    parsed=[z for z in read(N/'jobs.csv') if z['eligible']=='True' and z['window_kind']=='full']
    master={r['run_id']:r for r in parsed}
    aud=keyed(N/'audit.csv');meta=keyed(N/'metadata.csv','slurmid')
    hs=bins([r for r in read(N/'nodes.csv') if r['position']=='full'])
    index=read(CACHE/'index.csv')
    assert len(index)==len({z['file_hash'] for z in index})==len({z['array_sha256'] for z in index})==598
    cross=keyed(T/'step1/nlr/runs.csv')
    U=[z for z in read(T/'step4/results/jobs.csv') if z['source']=='S01']
    js={r['run_id']:r for r in U}
    assert len(master)==len(parsed)==len(U)==46 and len(meta)==41
    assert set(js)==set(master)==set(aud)==set(hs)==set(cross)
    sp=[r for r in read(T/'step4/audit/splits.csv') if r['source']=='S01' and r['role']=='test' and r['protocol']=='pool']
    assert len(sp)==46;old={r['run_id']:r for r in sp}
    groups=[];req=[]
    for j,a in sorted(js.items()):
        b=aud[j];c=master[j];q=cross[j];n=int(b['n']);h=sorted(z['host_id'] for z in hs[j]);m=meta.get(j[1:])
        assert h==sorted(q['host_group'].split('|')) and len(h)==len(set(h))==n
        assert a['group_id']==old[j]['group_id']=='NLR-'+q['original_job_id'] and j[1:]==q['session_id']==q['original_job_id']
        assert n==int(a['nodes'])==int(c['n'])==int(q['num_nodes']) and 4*n==int(a['active_cards'])==int(q['gpus_active'])
        assert a['task']==b['task']==c['task'] and a['quality']=='full'
        if m:
            assert int(m['nodes'])==n and m['model']==dict(LoRA='llama2_70b_lora',SD='stable_diffusion')[a['task']]
        start=datetime.fromisoformat(a['start_local']);end=datetime.fromisoformat(a['end_local'])
        assert start==datetime.fromisoformat(b['origin_local']) and end==datetime.fromisoformat(old[j]['observed_end_at'])
        close((end-start).total_seconds(),b['span_s']);close(a['span_s'],c['span_s']);close(a['valid_s'],c['valid_s'])
        assert old[j]['readable_at']==a['readable_at']==''
        groups.append(dict(run_id=j,group_id=a['group_id'],session=q['session_id'],attempt=q['attempt_id'],node_count=n,
            config_id=b['config_id'],business=a['task'],model=a['model'],metadata='left_missing' if m is None else 'matched',
            repeat_label=m.get('repeat','') if m else '',host_set='|'.join(h),platform=PLATFORM,domain=DOMAIN,
            start_local=a['start_local'],end_local=a['end_local'],tz='unknown',precision='us',anchor='latest necessary stream',
            earliest_stream=(start-timedelta(seconds=float(b['spread_left_s']))).isoformat(' '),
            latest_stream=(end+timedelta(seconds=float(b['spread_right_s']))).isoformat(' '),
            readable_at=a['readable_at'],start_is_application_verified=0,split_source=old[j]['split_id'],group_basis='one original Slurm ID/session, all channels, hosts and derivatives'))
        req.append(dict(run_id=j,platform=PLATFORM,domain=DOMAIN,state='running',business=a['task'],nodes=n,planned_cards_per_host=4,
               horizon_s=86400,origin_s=0,start_anchor='conditional_zero',offload=None,loader_workers=None))
    assert len(set(z['group_id'] for z in groups))==46
    assert len(set((r['config_id'],r['repeat_label']) for r in groups if r['metadata']=='matched'))==41
    put('audit/groups.csv',groups);put('audit/requests.csv',req)
    H=[from_row(z) for z in groups];rel=[];sums=[];times=[]
    for t in H:
        for sch in SCHEMES:
            selected=select(t,H,sch)
            donors=[h for h in H if h['id'] in selected]
            dh={n for h in donors for n in h['hosts']};over=set(t['hosts'])&dh
            sums.append(dict(scheme=sch,fold=sch+'-'+t['id'],run_id=t['id'],history='|'.join(selected),n_history=len(selected),shared_hosts=len(over),
                        target_hosts=t['n'],shared_fraction=len(over)/t['n'],history_hosts=len(dh),shared_codes='|'.join(sorted(over)),status='supported' if donors else 'no_history'))
            for h in H:
                no=reasons(t,h,sch)
                rel.append(dict(scheme=sch,fold=sch+'-'+t['id'],target_group=t['group'],target_run=t['id'],history_group=h['group'],history_run=h['id'],
                    same_group=int(t['group']==h['group']),time_basis='conditional_local_us_TZ_unknown',history_end=h['ends'],target_start=t['starts'],
                    readable_at=h['readable'],hosts_shared=len(set(t['hosts'])&set(h['hosts'])),identity_known=int(known(t) and known(h)),
                    allowed=int(not no),exclusion='|'.join(no)))
        earlier=select(t,H,'prior');strict=select(t,H,'strict_edges')
        times.append(dict(run_id=t['id'],as_recorded=len(earlier),earliest_start_latest_end=len(strict),removed='|'.join(sorted(set(earlier)-set(strict))),
                          strictly_before_and_disjoint_and_readable=len(select(t,H,'readable_prior_disjoint'))))
    put('audit/splits.csv',rel);put('audit/folds.csv',sums);put('audit/clock_check.csv',times)
    names=['groups.csv','requests.csv','splits.csv','folds.csv','clock_check.csv']
    save('audit/split_lock.json',{f:digest(O/'audit'/f) for f in names})
    print('groups',len(H),'pairs',len(rel),'nonempty',collections.Counter(r['scheme'] for r in sums if r['n_history']))
if __name__=='__main__':main()
