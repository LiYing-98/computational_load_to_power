# Revision of OLD/tests/hosts_check.py; independent test inputs and receipts.
"""J05/J06 offline audit of original call receipts. No imports of simulation code."""
from pathlib import Path
import hashlib,json,gzip,math,csv,argparse,io
from collections import Counter,defaultdict
from copy import deepcopy
from datetime import datetime

BASE=Path(__file__).resolve().parents[1]
if not __debug__: raise RuntimeError('Disable -O')
errors={}
checks=Counter()


def match(k,x,y,unit='W'):
    if x is None or y is None:
        assert x is y,(k,x,y)
    else:
        assert type(x) in (float,int) and type(y) in (float,int) and math.isfinite(x) and math.isfinite(y)
        diff=abs(x-y)
        assert math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-9),(k,x,y)
        if unit not in errors or diff>errors[unit]['max_abs']:
            errors[unit]=dict(max_abs=diff,at=k)
    checks[unit]+=1


def total(values):
    a=list(values)
    return None if None in a else math.fsum(a)


def ratings(h,i):
    v=h.get('limit_W')
    if isinstance(v,list):v=v[i]
    if v is not None:return v,'actual_limit'
    if h.get('gpu_tdp_W') is not None:return h['gpu_tdp_W'],'TDP'
    return None,'unresolved'


def put(w,lim):
    return min(w,lim) if w is not None and lim is not None else None


def calc(job,hw,r,source):
    tid,n,key=job['template'],job['N'],job['job_id']
    assert key==r['job_id'] and tid==r['template'] and n==r['N']
    assert set(r['hosts'])=={h for h,_ in job['slots']}
    grid={int(v['cards']):float(v['value']) for v in source['source_gpu'] if (v['business'] or v['tier'])==tid}
    cpu=[float(v['value']) for v in source['source_cpu'] if (v['business'] if v['model']=='C1' else 'B0')==tid]
    if grid:
        bands=sorted(grid)
        lo=max([i for i in bands if i<=n] or [bands[0]])
        hi=min([i for i in bands if i>=n] or [bands[-1]])
        p=grid[lo] if hi==lo else ((hi-n)*grid[lo]+(n-lo)*grid[hi])/(hi-lo)
        tag=('below' if n<bands[0] else 'above' if n>bands[-1] else
             'exact' if n in grid else 'interpolation')
        assert (r['lower_cards'],r['upper_cards'])==(lo,hi)
        cp,=cpu
    else:
        p=cp=None
        tag='direct'
    assert r['method']==tag
    match(key+'/source',p,r['card_W'])
    if r['native'] is not None:
        v=r['native']
        assert v['program_version']=='Step7/revision-1' and v['parameter_version']=='Step7/eb61b7c2'
        assert r['route']=='Step7' and v['status']=='partial' and 'N_UNKNOWN' in v['warnings']
        row,=[t for t in source['source_native'] if t['configuration']==v['configuration']]
        assert int(row['total_cards'])==n and v['model_ids']==[row['g_id'],row['cp_id']]
        assert ('NO_COMPLETED_RUN' in v['warnings'])==(row['restriction']=='NO_COMPLETED_RUN')
        assert sum(s['end_s']-s['start_s'] for s in v['segments'])==job['duration_s']
        for s in v['segments']:
            assert s['gpu_branch']=='F' and s['cpu_branch']=='C1' and s['raw_N_W'] is None
            match(key+'/native-gpu',float(row['card_W']),s['raw_card_W'])
            match(key+'/native-cpu',float(row['Cp_W']),s['Cp_W'])
    else:assert r['route']=='extension'
    g,c=job.get('gpu_policy','keep'),job.get('cpu_policy','keep')
    assert (r['gpu_policy'],r['cpu_policy'])==(g,c)
    def transfer(policy,key,ref,src,dst):
        if policy=='keep':return ref
        if policy=='direct':return job[key]
        assert policy=='ratio'
        return ref*dst/src if ref is not None and src and dst else None
    def add(a):return total(a) if a else None
    gpuvals=[]
    for h,m in r['hosts'].items():
        t=hw[h]
        wp=transfer(g,'card_W',p,job.get('source_gpu_tdp_W'),t.get('gpu_tdp_W'))
        wc=transfer(c,'Cp_W',cp,add(job.get('source_cpu_tdps_W')),add(t.get('cpu_tdps_W')))
        match(key+'/'+h+'/Cp',wc,m['Cp_W'])
        assert sorted(i for a,i in job['slots'] if a==h)==[z['slot'] for z in m['cards']]
        values=[]
        for card in m['cards']:
            i=card['slot']
            lim,src=ratings(t,i)
            val=put(wp,lim)
            stem=f'{key}/{h}/{i}'
            match(stem+'/pre',wp,card['precap_W'])
            match(stem+'/post',val,card['used_W'])
            assert card['limit_W']==lim and card['limit_source']=={
                'actual_limit':'limit_W','TDP':'gpu_tdp_W','unresolved':'unknown'}[src]
            assert card['capped'] is (val<wp if val is not None else None)
            values.append(val)
        match(key+'/'+h+'/G',total(values),m['G_W'])
        match(key+'/'+h+'/K',total(values+[wc]),m['K_W'])
        gpuvals.extend(values)
    match(key+'/job_G',total(gpuvals),r['job_gpu_W'])


def training(d):
    rows=d['calls']
    assert len(rows)==84 and len(d['grid'])==len(d['alternatives'])==17 and not d['no_jobs']
    assert len({x['receipt']['native']['configuration'] for x in rows if x['receipt']['native']})==9
    for row in rows:
        calc(row['inputs']['job'],row['inputs']['hosts'],row['receipt'],d['registry'])
    assert {v['receipt']['method'] for v in rows}=={'below','interpolation','exact','above','direct'}
    for n,x in d['alternatives'].items():
        r=x['receipt']
        calc(x['job'],x['hosts'],r,d['registry'])
        g=d['grid'][n]
        assert x['job']['age_s']>86400 and x['job']['duration_s']!=g['duration_s']
        for k in ('method','route','N','template','cpu_policy','gpu_policy','lower_cards','upper_cards'):
            assert g[k]==r[k]
        for hw in r['hosts'].values():
            assert g['Cp_W']==hw['Cp_W']
            for card in hw['cards']:
                assert all(card[k]==g[k] for k in card if k!='slot')
        match('cache-'+n,r['job_gpu_W'],g['job_gpu_W'])


def tick(a,b):
    return int((datetime.fromisoformat(b)-datetime.fromisoformat(a)).total_seconds())


def active(rows,t):
    return [r for r in rows if r['start']<=t<r['end']]


def components(c,s,z,reg,name):
    t=z['start']
    stem=name+'/'+t+'/'
    hw=c['hosts']
    cards={}
    cpu={}
    def alloc(h,i,k,w):
        assert (h,i) not in cards,stem+'duplicate slot'
        cards[h,i]=(k,w)
    states=active(s['states'],t)
    state={q['host_id']:q['state'] for q in states}
    assert len(state)==len(states)==len(hw) and set(state)==set(hw)
    jobs={q['job_id']:q for q in active(s['jobs'],t)}
    assert len(jobs)==len(z['training'])
    for r in z['training']:
        j=jobs[r['job_id']]
        assert r['age_s']==tick(j.get('actual_start',j['start']),t)
        calc(j,hw,r,reg)
        for h,v in r['hosts'].items():
            assert h not in cpu and state[h]=='training'
            cpu[h]=v['Cp_W']
            for a in v['cards']:alloc(h,a['slot'],'train_gpu',a['used_W'])
    loads={k:(row,slots) for row in active(s['loads'],t) for k,slots in row['instances'].items()}
    assert len(z['inference'])==len(loads)
    for r in z['inference']:
        key=r['instance_id']
        row,slots=loads[key]
        assert r['rho']==float(row['rho_exec']) and r['group']==row['group']
        wp=r['ref_W']*(1 if r['rho']==1 else r['k_raw'])/len(slots)
        match(stem+key+'/pre',wp,r['average_precap_W'])
        values=[]
        for (h,i),card in zip(slots,r['card_meter'],strict=True):
            assert (h,i)==(card['host_id'],card['slot']) and state[h]=='inference'
            lim,src=ratings(hw[h],i)
            val=put(wp,lim)
            assert (card['limit_W'],card['limit_source'])==(lim,src)
            match(stem+key+'/'+h+'/'+str(i),val,card['used_W'])
            assert card['capped'] is (None if val is None else val<wp)
            alloc(h,i,'infer_gpu',val)
            values.append(val)
        match(stem+key,total(values),r['used_W'])
        match(stem+key+'/known',sum(w for w in values if w is not None),r['known_W'])
        assert len(values)-values.count(None)==r['known_cards']
    for row in active(s['bare'],t):
        h,i=row['host_id'],row['slot']
        assert state[h] in ('training','inference')
        alloc(h,i,'bare',hw[h]['states_W'][row.get('state','bare')])
    out=defaultdict(list)
    for k in ('infer_gpu','train_gpu','bare'):
        out[k]=[w for m,w in cards.values() if m==k]
        cv=z['coverage_by_path'][k]
        assert cv['cards']==len(out[k]) and cv['known_cards']==len(out[k])-out[k].count(None)
        match(stem+k+'/known',sum(w for w in out[k] if w is not None),cv['known_W'])
    seen=set()
    for row in z['hosts']:
        h=row['host_id']
        assert h not in seen and state[h]==row['state']
        seen.add(h)
        st=state[h]
        if st in ('off','idle','standby'):
            assert row['path']=='whole' and all(a!=h for a,i in cards)
            ac=hw[h]['states_W'][st]
            out['whole'].append(ac)
        else:
            assert sorted(i for a,i in cards if a==h)==list(range(hw[h]['cards']))
            p=hw[h]['power']
            if p['path']=='direct':
                assert row['C_W'] is row['R_W'] is None
                b=p['B_W'];out['direct'].append(b)
            else:
                cv=p.get('C_W') if st=='inference' else cpu[h]
                rv=p.get('R_W') if st=='inference' else p.get('Rp_W')
                if 'borrow' in p:
                    donor=c['donors'][p['borrow']]
                    assert row['profile']['donor']==donor and row['profile']['unverified']
                    rv=donor['R_W']
                match(stem+h+'/cpu',cv,row['C_W'])
                match(stem+h+'/res',rv,row['R_W'])
                out['cpu_split'].append(cv)
                out['residual_split'].append(rv)
                b=total([cv,rv])
            match(stem+h+'/B',b,row['B_W'])
            ac=total([w for (a,i),(m,w) in cards.items() if a==h]+[b])
        assert ('AC_W' in row)==c.get('emit_host_power',False)
        if 'AC_W' in row:match(stem+h+'/host',ac,row['AC_W'])
    assert seen==set(hw)
    vals={k:total(out[k]) for k in ('infer_gpu','train_gpu','bare','cpu_split','residual_split','direct','whole')}
    vals['server']=total(vals.values())
    for k,v in vals.items():
        match(stem+k,v/1000 if v is not None else None,z['power_kW'][k],'kW')
    if vals['server'] is None:
        assert z['power_kW']['center'] is z['power_kW']['it'] is None
        assert z['facility']['center_valid_s']==0
    else:
        y=z['power_kW']
        center=(vals['server']/1000+y['shared'])/c['site']['eta_IT']+(y['cooling']+y['aux'])/c['site']['eta_nonIT']
        match(stem+'center',center,y['center'],'kW')
    return vals


def verify_cases(data,reg):
    for name,x in data.items():
        c,s=x['input']['config'],x['input']['schedule']
        r=x['receipt']
        cursor=s['start']
        energy=defaultdict(list)
        for z in r['segments']:
            assert z['start']==cursor and tick(cursor,z['end'])==z['duration_s']>0
            cursor=z['end']
            vals=components(c,s,z,reg,name)
            for k,v in vals.items():
                energy[k].append(v*z['duration_s']/3600000 if v is not None else None)
            e=z['power_kW']['center']
            energy['center'].append(e*z['duration_s']/3600 if e is not None else None)
        assert cursor==s['end']
        for k,vs in energy.items():match(name+'/'+k,total(vs),r['summary'][k+'_kWh'],'kWh')
        assert r['summary']['center_valid_s']==(0 if None in energy['center'] else tick(s['start'],s['end']))


def physical(cases,reg):
    assert len(cases)==13
    verify_cases(cases,reg)
    def at(name):return cases[name]['receipt']['segments']
    for key in ('uncached','detail','reversed','mixed','direct'):
        for a,b in zip(at('spread'),at(key),strict=True):
            assert a['power_kW']['server']==b['power_kW']['server'] and a['facility']==b['facility']
            expand=lambda z:sorted((c['host_id'],c['slot'],c['used_W']) for r in z['inference'] for c in r['card_meter'])
            assert expand(a)==expand(b)
    assert all(r['cache_hit'] for r in at('spread')[1]['inference'])
    assert not any(r['cache_hit'] for r in at('uncached')[1]['inference'])
    aa,bb=[at(k)[0]['inference'][1] for k in ('spread','equal')]
    assert aa['limit_W']==bb['limit_W'] and aa['precap_W']==bb['precap_W'] and aa['used_W']<bb['used_W']
    assert aa['request']!=bb['request']
    assert at('missing')[0]['coverage_by_path']['infer_gpu']['known_cards']==11
    assert at('missing')[0]['inference'][1]['known_cards']==3
    assert at('tdp')[0]['inference'][1]['card_meter'][-1]['limit_source']=='TDP'
    assert not at('no_jobs')[0]['training'] and not at('no_jobs')[0]['inference']
    assert at('direct_host')[0]['coverage_by_path']['direct']['hosts']==2
    assert at('missing_Cp')[0]['power_kW']['cpu_split'] is at('missing_Rp')[0]['power_kW']['residual_split'] is None
    corruption={}
    for name,k,v,case in [('double_cpu','cpu_split',.2,'spread'),('double_B','direct',.35,'direct'),
                            ('fill_null','residual_split',0.,'missing_Rp'),
                            ('aggregate_clip','infer_gpu',(bb['used_W']-aa['used_W'])/1000,'spread')]:
        victim=deepcopy(cases[case])
        q=victim['receipt']['segments'][0]['power_kW']
        q[k]=(q[k] or 0.)+v
        try: verify_cases({case:victim},reg)
        except AssertionError as e:
            if k not in str(e):raise
            corruption[name]=str(e)
        else:raise AssertionError('missed '+name)
    return dict(same_limit_sum_W=aa['limit_W'],precap_W=aa['precap_W'],
                spread_W=aa['used_W'],equal_W=bb['used_W'],tamper=corruption)


def rejected(d,count):
    assert len(d)==count and all(r['expected_reason'] in r['actual'] for r in d.values())
    return len(d)


def derivatives(d,reg):
    cases=d['cases']
    verify_cases(cases,reg)
    run=lambda key:cases[key]['receipt']
    out=[]
    for k,obj in cases.items():
        s=run(k)['summary']
        assert s['center_valid_s']==(86400 if k in ('empty','no_training') else 900)
        out.append(dict(case=k,version=obj['input']['schedule']['meta']['business_version'],
                        change=obj['change'],**{v:s[v] for v in ('duration_s','train_gpu_kWh','infer_gpu_kWh',
                        'bare_kWh','cpu_split_kWh','residual_split_kWh','direct_kWh','whole_kWh',
                        'server_kWh','it_kWh','cooling_kWh','aux_kWh','loss_kWh','center_kWh','center_valid_s')}))
    assert len(out)==len({v['version'] for v in out})==9
    assert all(not z['training'] and len(z['inference'])==4 for z in run('no_training')['segments'])
    assert all(not z['training'] and not z['inference'] and {h['state'] for h in z['hosts']}=={'idle','standby','off'}
               for z in run('empty')['segments'])
    detail = dict(run('detail')['summary'])
    assert detail.pop('resolved_hosts_valid_s')==900
    for k in ('resolved_hosts_kWh','known_resolved_hosts_kWh'):
        match('detail/'+k,detail.pop(k),detail['server_kWh'],'kWh')
    assert run('reference')['summary']==detail
    assert run('reference')['segments'][0]['training'][0]['age_s']==3600
    assert all(r['rho']==0 and r['used_W']>0 for r in run('zero')['segments'][0]['inference'])
    assert run('withdraw')['summary']['infer_gpu_kWh']==0<run('zero')['summary']['infer_gpu_kWh']
    assert run('rp250')['summary']['server_kWh']>run('reference')['summary']['server_kWh']
    assert run('fallback')['summary']['train_gpu_kWh']>run('reference')['summary']['train_gpu_kWh']
    a=run('swap');b=d['swap_head'];c=d['swap_tail']
    for k in ('checkpoint','quarter','hour','summary','training_stats'):assert a[k]==c[k],k
    assert c['previous_segments']==len(b['segments'])
    def remove_hit(zs):
        zs=deepcopy(zs)
        for z in zs:
            for r in z['inference']:r.pop('cache_hit')
        return zs
    assert remove_hit(a['segments'])==remove_hit(b['segments']+c['segments'])
    assert [z['training'][0]['hosts']['H02']['cards'][0]['slot'] for z in a['segments']]==[0,0,1]
    assert [z['duration_s'] for z in a['segments']]==[199,118,583]
    rejected(d['negative'],1)
    return out


def main(root,write):
    def read(name):return json.loads(gzip.decompress((root/(name+'.json.gz')).read_bytes()))
    d=read('training'); reg=d['registry']
    training(d)
    ph=physical(read('physical'),reg)
    rows=derivatives(read('derivatives'),reg)
    ex={'training':rejected(read('training_reject'),34),'physical':rejected(read('physical_reject'),10),
        'swap':1,'accounting':len(ph['tamper'])}
    report=dict(status='PASS',frozen=False,
        probes=dict(training_panel=len(d['calls']),native=sum(z['receipt']['native'] is not None for z in d['calls']),
                  extension=sum(z['receipt']['native'] is None for z in d['calls']),homogeneous_pairs=len(d['grid']),
                    empty_table=1,physical=13,C_cases=9,swap_resumes=1),
        expected_rejections=ex,counts=dict(checks),errors=errors,physical=ph,
        source_sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(root.glob('*.json.gz'))})
    buf=io.StringIO(newline='')
    f=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
    f.writeheader();f.writerows(rows)
    q=root/'variants.csv'
    y=root/'check.json'
    if write:
        if q.exists() or y.exists():raise FileExistsError('existing check output')
        q.write_bytes(buf.getvalue().encode())
        y.write_bytes((json.dumps(report,allow_nan=False,ensure_ascii=False,indent=2)+'\n').encode())
    else:
        assert json.loads(y.read_bytes())==report and q.read_bytes()==buf.getvalue().encode()
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=BASE/'audit/hosts')
    parser.add_argument('--write',action='store_true')
    a=parser.parse_args()
    main(a.out,a.write)
