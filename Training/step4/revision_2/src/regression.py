"""Replay only historical planning inputs with the new in-tree interfaces."""
from pathlib import Path
import argparse,csv,json,hashlib,math,sys,subprocess,importlib.util,collections
import plan_generate as G
import plan_evaluate as E
from plan_generate import load,read,write,dump,generate,aggregate,rows_of_curve,digest

ATOL={'W':1e-5,'kWh':1e-9,'s':1e-6,'card_h':1e-9,'h':1e-9}
def unit(key):
    if key.endswith('_kWh'):return 'kWh'
    if key.endswith('_W'):return 'W'
    if key.endswith('_h'):return 'card_h'
    if key=='hours':return 'h'
    if key.endswith('_s') and key!='phase_s':return 's'
    return 'exact'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def clean(x):return '' if x is None else str(x)
def portable_rows(rows,keys):
    return [{k:clean(r[k]) for k in keys} for r in rows]

class Replay:
    def __init__(self,repo,out):
        self.base=repo/'Training/step4'
        self.first=self.base/'revision'
        self.target=out/'results/reg'
        self.audit=out/'audit'
        self.target.mkdir(exist_ok=True,parents=True)
        self.audit.mkdir(exist_ok=True,parents=True)
        self.lib=G.registry(self.first/'registry/parameters.csv')
        assert sha(self.first/'registry/parameters.csv')==sha(self.base/'registry/parameters.csv')
        assert Path(G.__file__).resolve().parent==Path(E.__file__).resolve().parent==Path(__file__).resolve().parent
        self.checks=[]

    def test(self,scope,key,metric,baseline,actual,src,units=None):
        units=unit(metric) if units is None else units
        tol=ATOL.get(units,0)
        if not clean(baseline) or not clean(actual):
            delta='';ok=clean(baseline)==clean(actual)
        elif units in ATOL:
            delta=float(actual)-float(baseline)
            ok=math.isfinite(delta) and abs(delta)<=tol
        else:
            delta='';ok=clean(baseline)==clean(actual)
        self.checks.append(dict(check_id=f'REG{len(self.checks)+1:05d}',scope=scope,object=key,
            metric=metric,unit=units,baseline=baseline,actual=actual,atol=tol,delta=delta,status='PASS' if ok else 'FAIL',evidence='results/reg/'+src))

    def fixtures(self):
        # Load the archived thin adapter AFTER the corrected modules are in sys.modules.
        p=self.first/'tests/r01_fixtures.py'
        spec=importlib.util.spec_from_file_location('archived_adapter',p)
        old=sys.path[:];adapter=importlib.util.module_from_spec(spec)
        try:spec.loader.exec_module(adapter)
        finally:sys.path[:]=old
        assert adapter.generate is G.generate and adapter.evaluate is E.evaluate
        root=self.target/'fixtures'
        root.mkdir(exist_ok=True)
        cmd=[sys.executable,'-B',str(self.first/'tests/fixtures/check_examples.py')]
        data=subprocess.check_output(cmd+['--inputs'])
        (root/'fixture_inputs.json').write_bytes(data)
        actual=adapter.adapter(json.loads(data),root)
        path=root/'fixture_actual.json';dump(path,actual)
        receipt=subprocess.check_output(cmd+['--actual',str(path)])
        (root/'receipt.txt').write_bytes(receipt)
        old=load(self.first/'results/r01/fixtures/fixture_actual.json')
        assert len(old)==7 and set(actual)==set(old)
        for k in old:
            self.test('fixtures',k,'reply_digest',digest(old[k]),digest(actual[k]),'fixtures/fixture_actual.json')
        dump(self.audit/'reg_binding.json',dict(archived_adapter=sha(p),new_generator=sha(G.__file__),new_scorer=sha(E.__file__),
              adapter_bindings_verified=True,fixture_inputs_sha256=sha(root/'fixture_inputs.json'),fixture_result_sha256=sha(path),
              fixtures=len(actual),registry_sha256=sha(self.first/'registry/parameters.csv')))
    def catalog(self):
        entries=read(self.first/'results/r05_calls.csv');assert len(entries)==47
        data=[];event_log=[];bin_log=[]
        for x in entries:
            k=x['model_id'];p=self.first/f'plans/catalog/{k}.json'
            plan=load(p);old=self.first/'results/catalog'/k
            seed=plan.get('seed',2412);sc,ev,st=generate(plan,self.lib,seed)
            self.test('catalog',k,'plan_sha256',x['input_sha256'],sha(p),'catalog.csv')
            a=aggregate(ev,plan['installed'])
            q=list(rows_of_curve(a,900,plan));h=list(rows_of_curve(a,3600,plan))
            assert len(h)==1 and len(q)==4 and len(sc)==1
            for name,values in [('groups',sc),('intervals',ev),('pool_900',q),('pool_3600',h)]:
                before=read(old/(name+'.csv'))
                self.test('catalog',k,name+'_all_columns',digest(before),digest(portable_rows(values,list(before[0]))),
                          {'groups':'catalog.csv','intervals':'catalog_events.csv'}.get(name,'catalog_windows.csv'))
            summary=dict(first_W=q[0]['mean_W'],first_kWh=q[0]['total_kWh'],hour_kWh=h[0]['total_kWh'],
                         unknown_card_h=math.fsum(z['active_unknown_h'] for z in q))
            for field,val in summary.items():self.test('catalog',k,field,x[field],val,'catalog.csv')
            self.test('catalog',k,'supported',x['status']!='unsupported',sc[0]['group_W'] is not None,'catalog.csv')
            data.append(dict(model_id=k,status=x['status'],**summary,**sc[0],state_digest=digest(st)))
            event_log.extend(ev);bin_log.extend(q+h)
        write(self.target/'catalog.csv',data)
        write(self.target/'catalog_events.csv',event_log)
        write(self.target/'catalog_windows.csv',bin_log)

    def history(self):
        runs=read(self.base/'results/plan/runs.csv')
        first=self.first/'results/r01'
        archive={(r['plan_id'],r['scenario'],r['seed']):r for r in read(first/'runs.csv')}
        pool={(r['plan_id'],r['scenario'],r['seed']):r for r in read(first/'pool.csv')}
        table=[];energy=[];year=[];reserve=[]
        assert len(runs)==98
        for x in runs:
            plan=load(self.base/x['plan']);seed=int(x['seed'])
            k=(x['plan_id'],x['scenario_id'],x['seed']);s=k[1]
            assert plan['scenario']==s and plan['id']==k[0]
            fg=archive[k];ref=pool[k]
            key='|'.join(k+(plan['origin'],'pool'))
            sc,events,st=generate(plan,self.lib,seed)
            fields=dict(groups=len(sc),events=len(events),plan_library_seed_sha256=st['identity'],
               event_sha256=digest([{k:v for k,v in z.items() if k not in ('timezone','clock_origin','card_ids')} for z in events]))
            for n,v in fields.items():self.test('schedules',key,n,x[n],v,'schedules.csv')
            self.test('schedules',key,'event_digest',fg['event_digest'],digest(events),'schedules.csv')
            table.append(dict(plan_id=k[0],scenario=s,seed=seed,origin=plan['origin'],plan=x['plan'],**fields,
                    event_digest=digest(events),schedule_digest=digest(sc),state_digest=digest(st)))
            a=aggregate(events,plan['installed'])
            current=dict(plan,seed=seed)
            one=next(rows_of_curve(a,0,current));energy.append(one)
            for n in ref:
                if n.startswith('old_'):continue
                v=one[{'is_partial':'partial','total_W':'mean_W'}.get(n,n)]
                self.test('pool',key,n,ref[n],v,'pool.csv')
            if s=='reserve':
                for step in [60,900,3600]:
                    ws=list(rows_of_curve(a,step,current))
                    for w in ws:
                        reserve.append(dict(scale_s=step,start_s=w['start_s'],end_s=w['end_s'],known_support_s=w['known_support_s'],
                          revised_input_W=w['known_supported_W'] if w['eligible'] else None,revised_delta_W=w['delta_W'],
                          known_contribution_W=w['known_W'],exclusion=w['exclusion'],known_kWh=w['known_kWh'],total_kWh=w['total_kWh']))
            if s in ('B0_365d','B1_365d'):
                for step in (900,3600):
                    buckets=collections.defaultdict(list)
                    for w in rows_of_curve(a,step,current):
                        buckets[w['local_start'][:7]].append(w);buckets['2027'].append(w)
                    for month,g in buckets.items():
                        z=dict(plan_id=k[0],scenario=s,seed=seed,calendar=month,scale_s=step,windows=len(g),hours=len(g)*step/3600)
                        for field in ['installed_card_h','allocated_card_h','running_card_h','unknown_card_h','active_unknown_h','other_unknown_h','known_kWh','total_kWh']:
                            z[field]=math.fsum(w[field] for w in g) if all(w[field] is not None for w in g) else None
                        year.append(z)
                    wlist=buckets['2027']
                    cols=['start_s','end_s','running_card_h','active_unknown_h','other_unknown_h','known_kWh','total_kWh']
                    # Store only the distinct operating shapes and the exact hash of all windows for independent reconstruction.
                    self.test('annual_window',key+'|'+str(step),'window_digest',digest(portable_rows(read(first/f'{s}_{step}.csv'),cols)),digest(portable_rows(wlist,cols)),'annual.csv')
        write(self.target/'schedules.csv',table);write(self.target/'pool.csv',energy)
        write(self.target/'annual.csv',year);write(self.target/'reserve.csv',reserve)
        base={tuple(r[f] for f in ['plan_id','scenario','seed','calendar','scale_s']):r for r in read(first/'annual.csv')}
        assert len(year)==len(base)==52
        for z in year:
            k=tuple(str(z[f]) for f in ['plan_id','scenario','seed','calendar','scale_s'])
            for n in list(z)[5:]:self.test('annual','|'.join(k),n,base[k][n],z[n],'annual.csv')
        ra=read(first/'reserve.csv')
        keys=[k for k in ra[0] if not k.startswith('old_')]
        for t in (60,900,3600):
            self.test('reserve',str(t),'all_bounds_power_energy_support',digest(portable_rows([r for r in ra if int(r['scale_s'])==t],keys)),digest(portable_rows([r for r in reserve if int(r['scale_s'])==t],keys)),'reserve.csv')

    def clocks(self):
        old=self.first/'results/r01'
        p=load(self.first/'plans/offgrid.json');ev=generate(p,self.lib)[1]
        obs=read(self.first/'plans/offgrid_observed.csv')
        W=[];S=[]
        for clock in ('calendar','relative'):
            for shift,cov in [(0,.95),(0,.99),(30,.95)]:
                w,s=E.evaluate(ev,obs,'g1',shift,cov,clock)
                for z in w+s:z['shift_s']=shift
                W.extend(w);S.extend(s)
        for what,current in [('aligned_windows',W),('aligned_scores',S)]:
            oldrows=read(old/(what+'.csv'));write(self.target/(what+'.csv'),current)
            self.test('offgrid',what,'old_columns_digest',digest(oldrows),digest(portable_rows(current,oldrows[0])),what+'.csv')
            self.test('offgrid',what,'unverified_rows',len(oldrows),sum(z['identity']=='unverified' for z in current),what+'.csv')
        changes=[]
        for x in read(old/'metadata.csv'):
            change=json.loads(x['change'])
            try:
                _,s=E.evaluate(ev,[dict(r,**change) for r in obs],'g1',clock=x['clock'] or None)
                assert all(z['identity']=='unverified' for z in s)
                row='ok'
            except ValueError as e:row=str(e)
            changes.append(dict(name=x['name'],clock=x['clock'],change=x['change'],old=x['actual'],new=row))
            self.test('metadata',x['name'],'decision',x['expected'],row,'metadata.csv')
        write(self.target/'metadata.csv',changes)
        midnight=load(self.first/'plans/midnight.json');aged=load(self.first/'plans/aged.json')
        ref={(z['test_id'],z['mode']):z for z in read(self.first/'results/r01_replay.csv')}
        states={};replay=[];events=[]
        for case,mode,plan,until in [('midnight','direct',midnight,None),('midnight','part1',midnight,60),('midnight','part2',midnight,None),('independent','age60',aged,None)]:
            cursor=load(self.target/'part1.json') if mode=='part2' else None
            _,e,s=generate(plan,self.lib,2412,cursor,until)
            dump(self.target/(mode+'.json'),s);states[mode]=s
            x=list(rows_of_curve(aggregate(e,plan['installed']),900,plan))[-1]
            z=dict(test_id=case,mode=mode,plan_digest=s['identity'],seed=2412,start_s=x['start_s'],end_s=x['end_s'],clock_origin=plan['origin'],
               age_s=plan['groups'][0].get('age_s'),stage_in=e[0]['stage'],stage_out=e[-1]['stage'],phase_s=json.dumps(s['phase_at_entry_s'],sort_keys=True),
               unknown_card_h=x['unknown_card_h'],initial_state=digest(cursor) if cursor else '',final_state=digest(s),mean_W=x['mean_W'],
               energy_kWh=x['total_kWh'],status='OK',reason='',running_card_h=x['running_card_h'],known_kWh=x['known_kWh'],group_intervals=len(e))
            for k,v in z.items():self.test('continuation',case+'|'+mode,k,ref[case,mode][k],v,'continuation.csv')
            replay.append(z);events.extend(dict(mode=mode,**row) for row in e)
        self.test('continuation','midnight','same_final_state',True,states['direct']==states['part2'],'continuation.csv')
        write(self.target/'continuation.csv',replay);write(self.target/'admission.csv',events)
    def finish(self):
        write(self.target.parent/'regression.csv',self.checks)
        bad=[x for x in self.checks if x['status']!='PASS']
        print('REG comparisons',len(self.checks),'failures',len(bad),flush=True)
        if bad:
            print(collections.Counter((x['scope'],x['metric']) for x in bad).most_common(10));print(bad[:3]);raise AssertionError('Historical comparison failed')
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--repo',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args();t=Replay(a.repo.resolve(),a.out.resolve())
    t.fixtures();t.catalog();t.clocks();t.history();t.finish()
