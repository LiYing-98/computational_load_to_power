"""Standard library only. Rebuild ownership, watts and integrals without any production imports."""
import gzip,argparse,csv,hashlib,json,math,subprocess,sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

HERE=Path(__file__).absolute().parent
def get(p):
    def unique(pairs):
        if len(pairs)!=len(dict(pairs)):raise ValueError('duplicate JSON key')
        return dict(pairs)
    def bad(v):raise ValueError(v)
    return json.loads(p.read_text('utf-8-sig'),object_pairs_hook=unique,parse_constant=bad)
def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def ts(t): return int(datetime.fromisoformat(t).timestamp())
def sha(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest()
def add(*values):
    return None if None in values else math.fsum(values)
def mul(x,y): return x*y if x is not None else None
def at(records,t): return [r for r in records if r['start']<=t<r['end']]
def one(records):
    assert len(records)==1
    return records[0]
def cap(h,i):
    v=h.get('limit_W')
    if isinstance(v,list): v=v[i]
    return h.get('gpu_tdp_W') if v is None else v
def finite(a,b,ratio=False):
    return math.isclose(a,b,abs_tol=1e-10 if ratio else 1e-6,rel_tol=1e-10 if ratio else 1e-9) and math.isfinite(a) and math.isfinite(b)
def validate(out):
    assert __debug__
    e=out/'evidence'
    d=out/'results'
    idx=get(e/'joint/index.json')
    combos={(x['L'],x['B']):x for x in get(out/'contracts/gpu_combinations.json')}
    scan={(x['L'],x['B']):x for x in table(e/'gpu/scan.csv') if x['case']=='grid_23'}
    assert len(combos)==len(scan)==36
    gate=defaultdict(lambda:dict(tested=0,passed=0,expected_rejections=0,not_run=0,max_abs_diff=0,status='PASS'))
    count=defaultdict(int)
    def test(g,n=1,negative=0):
        gate[g]['tested']+=n
        gate[g]['passed']+=n
        gate[g]['expected_rejections']+=negative
    def check(a,b,g='A11',ratio=False):
        count['numeric_or_null_checks']+=1
        if a is None or b is None: assert a is b,(name,t,g,a,b)
        else:
            assert finite(a,b,ratio),(name,t,g,a,b)
            gate[g]['max_abs_diff']=max(gate[g]['max_abs_diff'],abs(a-b))
    stats={}
    balance=[]
    grid=[]
    failed={'one_unresolved_host','no_aux','gap','shortfall','no_limit','no_initial','no_B','no_match','missing_feature','multi_cpu_unknown'}
    assert set(idx)=={p.name for p in d.iterdir() if p.is_dir()} and failed<=idx.keys()
    for name in idx:
        root=d/name
        case=get(out/'cases'/(name+'.json'))
        cfg,s=case['config'],case['schedule']
        site,hosts=cfg['site'],cfg['hosts']
        z=get(root/'segments.json')
        for code in ('business_version','schema_version','mode','policy_version','layout_version','site_id','facility_id'):
            assert get(root/'receipt.json')['meta'][code]==s['meta'][code]
        res=get(root/'resolution.json') if (root/'resolution.json').exists() else {}
        start,end=ts(s['start']),ts(s['end'])
        events={start,end,*range((start//900+1)*900,end,900)}
        for a in [s[k] for k in ('jobs','loads','states','bare')]+[case['weather'],case['actions'],cfg['catalog']]+list(cfg['bindings'].values()):
            events.update(ts(x[k]) for x in a for k in ('start','end') if start<ts(x[k])<end)
        events.update(ts(x) for x in s.get('cuts',[]) if start<ts(x)<end)
        assert [ts(x['start']) for x in z]+[ts(z[-1]['end'])]==sorted(events)
        assert all(x['end']==y['start'] for x,y in zip(z,z[1:]))
        actual=[]
        last=site['initial']
        cards=hostsec=gpu_train=host_train=0
        for r in z:
            t=r['start']
            dt=ts(r['end'])-ts(t)
            assert dt==r['duration_s']>0
            modes={x['host_id']:x['state'] for x in at(s['states'],t)}
            assert set(modes)==set(hosts) and len(at(s['states'],t))==len(hosts)
            used=set()
            def own(h,i,role):
                assert h in hosts and 0<=i<hosts[h]['cards'] and (h,i) not in used
                assert (role=='bare' and modes[h] in ('training','inference')) or modes[h]==role
                used.add((h,i))
            active=defaultdict(list)
            by_instance=[]
            by_job=[]
            idle=defaultdict(list)
            cp=defaultdict(list)
            expect={k:(row,slots) for row in at(s['loads'],t) for k,slots in row['instances'].items()}
            assert set(expect)=={x['instance_id'] for x in r['inference']} and len(expect)==len(r['inference'])
            for a in r['inference']:
                k=a['instance_id']
                load,slots=expect[k]
                bound=one(at(cfg['bindings']['instance/'+k],t))['slots']
                assert slots==a['slots'] and sorted(slots)==sorted(bound)
                assert load['group']==a['group']
                dep=cfg['deployments'][a['group']]
                assert (a['L'],a['B'])==(dep['L'],dep['B'])
                q=Decimal(str(load['rho_exec']))
                assert q==Decimal(str(load['rho_online_exec']))+Decimal(str(load['rho_batch_exec']))
                rho=float(q/(100 if load['unit']=='percent' else 1))
                assert rho==a['rho']
                limits=[cap(hosts[h],i) for h,i in slots]
                maximum=add(*limits)
                if 'error' in a:
                    assert name=='missing_feature' and 'missing features' in a['error']
                    pre=None
                else:
                    assert a['reference_version']=='S8R2.1' and a['policy_version']=='raw_ratio_v2' and a['prediction_available']
                    assert a['fit_id']!='F_95000eccb96da47b4fe1d005'
                    if a['L']=='L3': assert a['fit_id']=='F_50745942c01f83988fbb2ce1'
                    pair=combos[a['L'],a['B']]
                    pool=res[a['group']]['features'] if res else dep['features']
                    assert res[a['group']]['source_sha256']==a['source_sha256']
                    assert sha(pool)==a['values_sha256']==res[a['group']]['values_sha256']
                    assert all(pool[u]==v for u,v in dep['features'].items())
                    assert sha({u:pool[u] for u in pair['L_order']})==a['reference_input_sha256']
                    assert sha([rho,{u:pool[u] for u in pair['B_reference_order']}])==a['ratio_input_sha256']
                    assert a['endpoint_override']==(rho==1) and a['rho_request']==rho and a['k']==a['k_raw']
                    check(a['native']*len(slots),a['ref_W'])
                    factor=1 if rho==1 else a['k']
                    check(factor,a['k_used'],'A05',True)
                    pre=a['ref_W']*factor
                    check(a['ref_W']*a['k'],a['model_W'])
                    check(pre,a['precap_W'])
                    check(maximum,a['limit_W'])
                    if a['endpoint_override']: test('A05')
                    count['instance_outputs']+=1
                    count['cache_hits']+=int(a['cache_hit'])
                avg=None if pre is None else pre/len(slots)
                check(avg,a['average_precap_W'])
                physical_cards={(c['host_id'],c['slot']):c for c in a['card_meter']}
                assert 'weights' not in a and 'fraction' not in a
                assert len(physical_cards)==len(slots)==len(a['card_meter'])
                used_W=[]
                for (h,i),lim,pair in zip(slots,limits,a['limits'],strict=True):
                    own(h,i,'inference')
                    c=physical_cards[h,i]
                    val=hosts[h].get('limit_W')
                    if isinstance(val,list):val=val[i]
                    src='actual_limit' if val is not None else 'TDP' if lim is not None else 'unresolved'
                    assert pair==[lim,src] and c['limit_source']==src
                    w=None if avg is None or lim is None else min(avg,lim)
                    check(avg,c['precap_W'])
                    check(lim,c['limit_W'])
                    check(w,c['used_W'])
                    assert c['capped'] is (None if w is None else w<avg)
                    used_W.append(w)
                    active[h].append(w)
                w=add(*used_W)
                by_instance.append(w)
                count['inference_slots']+=len(slots)
                check(w,a['used_W'])
                check(None if w is None else pre-w,a['reduction_W'])
                check(math.fsum(x for x in used_W if x is not None),a['known_W'])
                hit=sum(x is not None and x<avg for x in used_W)
                assert a['capped_cards']==hit and a['capped'] is (None if w is None else bool(hit))
                assert a['known_cards']==sum(x is not None for x in used_W)
                assert bool(a['unresolved_reasons'])==(w is None)
                for h in set(x[0] for x in slots):
                    placement=one([q for a0 in r['hosts'] if a0['host_id']==h for q in a0['allocation'] if q.get('instance_id')==k])
                    assert 'fraction' not in placement and sorted(placement['slots'])==sorted(i for host,i in slots if host==h)
                    check(add(*(v for (host,i),v in zip(slots,used_W) if host==h)),placement['W'],'A06')
            assert set(r['groups'])=={x['group'] for x in r['inference']}
            for key,group in r['groups'].items():
                members=[x['used_W'] for x in r['inference'] if x['group']==key]
                assert len(members)==group['instances'] and group['known_instances']==sum(x is not None for x in members)
                check(group['group_W'],add(*members),'A06')
                check(group['known_group_W'],sum(x for x in members if x is not None),'A06')
            jobs={j['job_id']:j for j in at(s['jobs'],t)}
            assert len(jobs)==len(r['training']) and set(jobs)=={j['job_id'] for j in r['training']}
            for a in r['training']:
                j=jobs[a['job_id']]
                assert a['N']==j['N']==len(j['slots']) and a['age_s']==ts(t)-ts(j.get('actual_start',j['start']))
                assert sorted(j['slots'])==sorted(one(at(cfg['bindings']['job/'+j['job_id']],t))['slots'])
                assert sorted(j['slots'])==sorted([h,c['slot']] for h,v in a['hosts'].items() for c in v['cards'])
                if a['route']=='Step7':
                    assert a['native']['segments'][0]['raw_card_W']==a['card_W']
                    count['native_training_segments']+=1
                watts=[]
                for h,m in a['hosts'].items():
                    hw=hosts[h]
                    src=a['card_W']
                    if a['gpu_policy']=='direct': src=j['card_W']
                    if a['gpu_policy']=='ratio': src*=hw['gpu_tdp_W']/j['source_gpu_tdp_W']
                    cc=a['cpu_source']['W']
                    if a['cpu_policy']=='direct': cc=j['Cp_W']
                    if a['cpu_policy']=='ratio':
                        cc=cc*sum(hw['cpu_tdps_W'])/sum(j['source_cpu_tdps_W']) if j.get('source_cpu_tdps_W') else None
                    check(cc,m['Cp_W'],'A07')
                    cp[h].append(cc)
                    values=[]
                    for card in m['cards']:
                        i=card['slot']
                        own(h,i,'training')
                        maximum=cap(hw,i)
                        w=min(src,maximum) if maximum is not None else None
                        check(w,card['used_W'],'A07')
                        check(src,card['precap_W'],'A07')
                        values.append(w)
                        gpu_train+=dt
                    check(add(*values),m['G_W'],'A07')
                    active[h].append(add(*values))
                    watts.extend(values)
                by_job.append(add(*watts))
                check(add(*watts),a['job_gpu_W'],'A07')
            for item in at(s['bare'],t):
                h,i=item['host_id'],item['slot']
                own(h,i,'bare')
                idle[h].append(hosts[h]['states_W'][item.get('state','bare')])
            terms=defaultdict(list)
            for h,hw in hosts.items():
                hostsec+=dt
                st=modes[h]
                a=one([x for x in r['hosts'] if x['host_id']==h])
                assert a['state']==st and a['installed']==hw['cards']
                if st in ('idle','standby','off'):
                    for i in range(hw['cards']): own(h,i,st)
                    expected=hw['states_W'][st]
                    assert a['path']=='whole' and not a['allocation'] and not a['bare_slots']
                    terms['whole'].append(expected)
                else:
                    ar=add(*active[h])
                    br=add(*idle[h])
                    check(ar,a['active_W'],'A06')
                    check(br,a['bare_W'],'A06')
                    q=hw.get('power')
                    if q is None:
                        found=[v for v in at(cfg['catalog'],t) if v['key']==hw.get('profile') and v['state']==st and
                               all(hw.get(key)==val for key,val in v['hardware'].items())]
                        q=one(found) if found else {}
                    path=q.get('path')
                    assert path==a['path']
                    cc=rr=None
                    if path=='direct':
                        ng=q['B_W'] if 'B_W' in q else None
                        terms['direct'].append(ng)
                    elif path is None:
                        ng=None
                    elif st=='training':
                        cc=q.get('Cp_W',cp[h][0] if len(cp[h])==1 else None)
                        rr=cfg['donors'][q['borrow']]['R_W'] if 'borrow' in q else q.get('Rp_W')
                        ng=add(cc,rr)
                    else:
                        cc=q.get('C_W')
                        rr=q.get('R_W')
                        ng=add(cc,rr)
                    for k,v in [('C_W',cc),('R_W',rr),('B_W',ng)]: check(a[k],v,'A08')
                    if path!='direct':
                        terms['cpu_split'].append(cc)
                        terms['residual_split'].append(rr)
                    kind='train' if st=='training' else 'infer'
                    host_train+=dt*int(bool(cp[h]))
                    for key,v in [(kind+'_gpu',ar),(kind+'_cpu',cc),(kind+'_residual',rr),('non_gpu',ng),('bare',br)]:
                        terms[key].append(v)
                    expected=add(ar,br,ng)
                check(expected,a['AC_W'],'A08')
                terms['host_control'].append(expected)
            assert len(used)==sum(h['cards'] for h in hosts.values())
            cards+=len(used)*dt
            assert len(r['hosts'])==len(hosts)
            # Reconstruct GPU and mutually exclusive terms without the AC control.
            sums={k:add(*terms[k]) for k in ('whole','train_cpu','train_residual','infer_cpu','infer_residual','cpu_split','residual_split','direct')}
            sums.update(infer_gpu=add(*by_instance),train_gpu=add(*by_job),bare=add(*(v for vs in idle.values() for v in vs)))
            sums['non_gpu']=add(sums['cpu_split'],sums['residual_split'],sums['direct'])
            sums['gpu_total']=add(sums['infer_gpu'],sums['train_gpu'],sums['bare'])
            sums['server']=add(sums['gpu_total'],sums['non_gpu'],sums['whole'])
            check(sums['server'],add(*terms['host_control']),'A08')
            power={k:mul(v,.001) for k,v in sums.items()}
            power['resolved_hosts']=math.fsum(v for v in terms['host_control'] if v is not None)/1000
            power['resolved_instances']=math.fsum(w for w in by_instance if w is not None)/1000
            f=r['facility']
            ext=f['external']
            shared=sum(x['count']*(x['unit_W']+x['extra_optics_W']) for x in ext['trace']['items'])/1000
            expected_it=add(power['server'],shared)
            assert f['cooling_input']['boundary']=='site_IT_AC_input' and f['formal'] is False
            check(expected_it,f['cooling_input']['it_kW'],'A10')
            check(shared,ext['shared_kW'],'A10')
            aux=site['aux_kW']
            y=f['thermal']
            if last is None:
                assert y['reason']=='no_restart_state'
            elif y['valid_s']>0: check(last['T_C'],y['T0_C'],'A10')
            last=f['next_state']
            assert (last is not None)==y['complete']
            if last:
                assert last['start']==r['end'] and y['valid_s']==dt
                check(last['T_C'],y['T1_C'],'A10')
            valid=y['valid_s']
            cool=y['known_cool_kWh']*3600/dt if y['complete'] and valid==dt else None
            check(cool,y['P_cool_kW'],'A10')
            ac=expected_it/site['eta_IT']+(cool+aux)/site['eta_nonIT'] if cool is not None and expected_it is not None and aux is not None else None
            loss=ac-expected_it-cool-aux if ac is not None else None
            power.update(shared=shared,it=expected_it,aux=aux,cooling=cool,loss=loss,center=ac)
            assert power.keys()==r['power_kW'].keys()
            for k,v in power.items(): check(v,r['power_kW'][k])
            prefix={}
            if valid: prefix['cooling']=y['known_cool_kWh']
            if valid and aux is not None:
                known=expected_it*valid/3600/site['eta_IT']+(y['known_cool_kWh']+aux*valid/3600)/site['eta_nonIT']
                prefix=dict(cooling=y['known_cool_kWh'],center=known,loss=known-(expected_it+aux)*valid/3600-y['known_cool_kWh'])
                for k,v in prefix.items(): check(v,f['known_'+k+'_kWh'],'A10')
            actual.append((ts(t),dt,power,valid,prefix))
            count['segments']+=1
        assert cards==site['n_cards']*(end-start) and hostsec==len(hosts)*(end-start)
        count['card_s']+=cards
        count['host_s']+=hostsec
        totals=get(root/'training_stats.json')['total']
        check(totals['card_h'],gpu_train/3600,'A07')
        check(totals['host_h'],host_train/3600,'A07')
        def window(w):
            aa,bb=ts(w['start']),ts(w['end'])
            selected=[row for row in actual if aa<=row[0]<bb]
            assert sum(v[1] for v in selected)==bb-aa==w['duration_s']
            for k in actual[0][2]:
                energy=seconds=0
                ok=True
                for x,duration,p,valid,prefix in selected:
                    if p[k] is None:
                        ok=False
                        if k in prefix: energy+=prefix[k];seconds+=valid
                    else:
                        energy+=p[k]*duration/3600
                        seconds+=duration
                check(w[k+'_kWh'],energy if ok else None)
                check(w['known_'+k+'_kWh'],energy)
                check(w[k+'_valid_s'],seconds)
            center=w['center_kWh']
            check(w['pue'],center/w['it_kWh'] if center is not None and w['it_kWh'] else None,ratio=True)
            check(w['mean_kW'],mul(center,3600/(bb-aa)))
            check(w['coverage'],w['center_valid_s']/(bb-aa),ratio=True)
        summary=get(root/'summary.json')
        assert (summary['center_kWh'] is None)==(name in failed),name
        window(summary)
        for level,size in [('quarter',900),('hour',3600)]:
            wins=get(root/(level+'.json'))
            assert [ts(w['start']) for w in wins]==[start,*range((start//size+1)*size,end,size)]
            assert ts(wins[-1]['end'])==end and all(x['end']==y['start'] for x,y in zip(wins,wins[1:]))
            for w in wins: window(w)
            count[level]+=len(wins)
            peak=max((w['mean_kW'] for w in wins if w['duration_s']==size),default=None) if name not in failed else None
            check(summary['peak_'+level+'_kW'],peak)
            assert summary['peak_'+level+'_at']==[w['start'] for w in wins if peak is not None and w['mean_kW']==peak]
        stats[name]=summary
        balance.append(dict(case=name,segments=len(z),host_s=hostsec,card_s=cards,**{k:v for k,v in summary.items() if not isinstance(v,list)}))
        test('A11',len(z))
        test('A06')
        test('A08')
        if gpu_train: test('A07')
        if name.startswith('L'):
            a=one(one(z)['inference'])
            p=(a['L'],a['B'])
            assert name=='_'.join(p)
            for key in ('fit_id','candidate_id'): assert a[key]==scan[p][key]
            for key in ('rho','ref_W','k_raw','k_used','precap_W','used_W','limit_W'):
                check(a[key],float(scan[p][key]),'A04',key.startswith('k_'))
            grid.append(dict(case=name,fit=a['fit_id'],candidate=a['candidate_id'],gpu_W=a['used_W'],center_kW=summary['mean_kW']))
            test('A04')
    assert len(grid)==36
    for a,b in [('shared','online23'),('split','direct'),('split','cross'),('split','uncached'),('old_borrowed','old_within_day'),
                ('old_borrowed','engineering'),('old_online_only','old_batch_only'),('bridge_train','bridge_direct')]:
        for k in ('server_kWh','it_kWh','center_kWh','pue'): check(stats[a][k],stats[b][k],'A08')
        test('A08')
    move=get(d/'moving/segments.json')
    assert [r['training'][0]['age_s'] for r in move]==[0,317]
    assert [r['training'][0]['hosts']['T']['cards'][0]['slot'] for r in move]==[0,4]
    assert get(d/'moving/training_stats.json')['total']['jobs']==1
    test('A07',3)
    assert stats['split']['non_gpu_kWh']==.175 and stats['direct']['direct_kWh']==.175
    assert stats['one_unresolved_host']['resolved_hosts_kWh']>0 and stats['one_unresolved_host']['server_kWh'] is None
    assert stats['no_aux']['cooling_valid_s']==900 and stats['no_aux']['center_valid_s']==0
    assert stats['varied']['infer_gpu_kWh']<stats['split']['infer_gpu_kWh']
    assert stats['no_match']['infer_gpu_kWh'] and stats['no_limit']['infer_gpu_kWh'] is None
    assert stats['matched_no_job']['train_gpu_kWh']==0 and stats['old_weather_gap']['center_valid_s']==86400
    assert all(stats['winter_'+p]['FC_s']>0 for p in ('capacity','fixed'))
    assert 0<stats['shortfall']['center_valid_s']<900 and stats['shortfall']['unmet_s']>0
    assert stats['gap']['center_valid_s']==380 and stats['gap']['it_valid_s']==900
    assert [x['facility']['reason'] for x in get(d/'gap/segments.json')]==[None,'missing_input','no_restart_state']
    assert [round(w['train_gpu_kWh']*3600) for w in get(d/'interval/quarter.json')]==[480,900,480]
    check(stats['interval']['train_gpu_kWh'],31/60,'A12')
    test('A12',4)
    assert get(e/'joint/snapshot_no_state.json')['scope']=='partial'
    assert get(e/'cli/snapshot.json')['segment']==get(e/'joint/snapshot.json')['segment']
    def default(k):return json.loads(gzip.decompress((e/'nohost'/(k+'.json.gz')).read_bytes()))
    assert get(e/'cli/simulate.json')['summary']==default('simple')['summary']
    assert get(e/'cli/validate.json')['physical_layout_valid']
    assert sum(x['available'] for x in get(e/'cli/resolve.json')['G']['combinations'])==2
    test('A02',5)
    test('A10',6)
    mig=get(e/'joint/migration.json')
    assert len(mig)==15 and {k for k,v in mig.items() if v['status']=='rejected'}=={'missing_key','empty_features'}
    assert all('old_'+k in idx for k,v in mig.items() if v['status']=='converted')
    test('A09',15,2)
    for name in ('midnight','filled'):
        f=e/'joint'/name
        first,resume=get(f/'first.json'),get(f/'resume.json')
        full=default(name)
        assert first['checkpoint']['partial']
        for k in ('summary','hour','quarter','training_stats','checkpoint'):
            assert resume[k]==full[k],(name,k)
        rows=first['segments']+resume['segments']
        ref=full['segments']
        for a,b in zip(rows,ref,strict=True):
            for v in (a,b):
                for rec in v['inference']: rec.pop('cache_hit',None)
            assert a==b,(name,a['start'])
        test('A12',len(rows)+5)
    assert count['cache_hits']==get(e/'joint/calls.json')['cache_hits']
    series=['old_mixed','bridge_cap','bridge_train','bridge_direct','matched_mixed']
    bridge=[dict(case=k,**{a:stats[k][a] for a in ('infer_gpu_kWh','train_gpu_kWh','train_cpu_kWh','train_residual_kWh',
        'non_gpu_kWh','server_kWh','shared_kWh','it_kWh','cooling_kWh','aux_kWh','loss_kWh','center_kWh','pue','peak_quarter_kW')}) for k in series]
    return dict(status='PASS',gates=dict(gate),counts=dict(count),cases=len(idx),partial_cases=sorted(failed),
                extra_cut_delta_kWh=stats['midnight']['center_kWh']-stats['no_cut']['center_kWh']),dict(balance=balance,center36=grid,bridge=bridge)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=HERE)
    parser.add_argument('--record',action='store_true')
    args=parser.parse_args()
    out=args.out.resolve() if args.record else args.out.absolute()
    assert __debug__
    if not args.record:
        for code,option in [('train','--read-only'),('gpu','--offline'),('facility','--read-only'),('legacy','--offline')]:
            subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(HERE/'tests'/(code+'_check.py')),'--out',str(out),option],check=True)
        for code in ['boundary_check','audit']:
            subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(HERE/'tests'/(code+'.py')),
                            '--out',str(out),'--offline'],check=True)
        subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(HERE/'tests/review131.py'),
                        '--out',str(out)],check=True)
    result,tables=validate(out)
    target=out/'evidence/joint'
    if args.record:
        assert out.is_relative_to(HERE/'local')
        (target/'check.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n','utf8')
        for name,rows in tables.items():
            with (target/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
    else:
        assert get(target/'check.json')==result
        for name,rows in tables.items():
            assert table(target/(name+'.csv'))==[{k:str(v) if v is not None else '' for k,v in r.items()} for r in rows]
    if not args.record and out==HERE and (HERE/'acceptance.json').is_file():
        import runpy
        runpy.run_path(str(HERE/'tests/final_index.py'))['verify'](HERE)
    print(json.dumps(result))
if __name__=='__main__': main()
