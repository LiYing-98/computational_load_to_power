"""J15. Verify sealed trajectories against calendar intersections and raw S01/C0 rows.
Standard library only. This checker cannot simulate a missing thermal trajectory.
"""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime
import csv,io,hashlib,json,gzip,math,argparse,time

if not __debug__: raise RuntimeError("disable -O")
NEW=Path(__file__).resolve().parents[1]
RUNS=('base','low','high')
POWERS=('train_pre','train_gpu','server','it','cooling','aux','loss','center')
FIXED=('start end duration_s active_node_s active_gpu_s unused_gpu_s inference_gpu_s whole_gpu_s '
       'infer_capped_s standby_s idle_s off_s infer_gpu_kW bare_kW cpu_split_kW residual_split_kW '
       'direct_kW whole_kW infer_pre_kW infer_model_kW train_cpu_kW train_residual_kW infer_cpu_kW '
       'infer_residual_kW shared_kW aux_kW weather_hour active_jobs jobs_sha256').split()


def filehash(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def sig(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),
        ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def contents(path):
    with gzip.open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def read(path):
    with (gzip.open(path,'rb') if path.suffix=='.gz' else path.open('rb')) as f:return json.load(f)


def rows(path):
    with (gzip.open(path,'rt',encoding='utf-8-sig',newline='') if path.suffix=='.gz'
          else path.open(encoding='utf-8-sig',newline='')) as f:
        yield from csv.DictReader(f,strict=True)


def sha_check(base,index,files):
    m=read(base/index)
    for name in files:assert filehash(base/name)==m[name],(base.name,name)
    return filehash(base/index)


class Comparison:
    def __init__(self,code):
        self.code=code
        self.errors={}
        self.counts=Counter()
        self.events=defaultdict(list)
        self.ps={}
        self.stats=defaultdict(Counter)
        self.traces={}
        self.bands=[]

    def eq(self,x,y,unit,loc):
        x,y=float(x),float(y)
        self.counts[unit]+=1
        e=abs(x-y)
        if unit not in self.errors or e>self.errors[unit]['max_abs']:
            self.errors[unit]=dict(max_abs=e,at=loc)
        a,r=(1e-10,1e-10) if unit=='ratio' else (1e-6,1e-9)
        assert math.isfinite(x) and math.isfinite(y) and e<=max(a,r*max(abs(x),abs(y))),(loc,x,y)

    def open(self):
        paths=self.paths=[NEW/'results'/self.code/run for run in RUNS]
        self.seals={}
        fixed=[]
        self.summaries=[]
        self.records=[]
        design=read(NEW/'configs/stress.json')
        assert design['only_above']==64 and design['method']=='upper only'
        self.factors=(1.,design['low'],design['high'])
        assert 0<self.factors[1]<1<self.factors[2]
        for run,p in zip(RUNS,paths):
            self.seals[run]=sha_check(p,'seal.json',['summary.json','training.csv.gz','training.json',
                'binding.json','segments.csv.gz','quarter.csv','weather.csv.gz','inference.csv.gz','timing_0.json','input.json'])
            q=read(p/'summary.json')
            b=read(p/'binding.json')
            x=read(p/'input.json')
            t=read(p/'training.json')
            assert q['run']==b['lock']['run']==run and q['scope']=='planning' and q['source']=='synthetic'
            assert not q['formal'] and q['energy_complete'] and q['center_valid_s']==q['duration_s']==x['seconds']
            assert q['scenario_id']==b['raw']['scenario_id']==x['manifest']['scenario_id']
            assert q['business_version']==b['raw']['business_version']==x['manifest']['business_version']
            assert t['factor']==self.factors[len(fixed)] and t['strategy']=='S01 F+C0'
            self.records.append(t); self.summaries.append(q)
            assert b['lock'].pop('run')==run
            b['lock'].pop('prediction')
            assert b['lock']['design']==sig(design)
            assert b['lock']['history']==x['fingerprint']
            assert not b['actions'] and b['lock']['actions']==sig([])
            # Extra checkpoint declarations may differ. All actual event boundaries must match below.
            b['lock'].pop('cuts')
            fixed.append(dict(binding=sig(b),business=x['fingerprint'],weather=contents(p/'weather.csv.gz'),
                              inference=contents(p/'inference.csv.gz')))
            if run=='base':
                self.profile=b['profile']
                self.rates=b['rates']
                self.site=b['site']
                self.initial=b['initial']
                self.source=NEW/'audit/business'/q['scenario_id']
                self.seconds=x['seconds'];self.first=q['start'];self.last=q['end']
                self.origin=datetime.fromisoformat(self.first)
                self.end=datetime.fromisoformat(self.last)
                assert int((self.end-self.origin).total_seconds())==self.seconds
        assert fixed[0]==fixed[1]==fixed[2],('fixed inputs',fixed)
        self.fixed=fixed[0]
        self.seals['business']=sha_check(self.source,'sealed.json',['job_placement.csv.gz','input.json'])
        assert read(self.source/'input.json')['fingerprint']==self.fixed['business']
        ref=NEW/'audit/hosts'
        self.seals['registry']=filehash(ref/'training.json.gz')
        assert self.seals['registry']==read(ref/'check.json')['source_sha256']['training.json.gz']
        raw=read(ref/'training.json.gz')['registry']
        grid={int(r['cards']):float(r['value']) for r in raw['source_gpu'] if r['tier']=='B0'}
        cpu,=[float(r['value']) for r in raw['source_cpu'] if r['model']=='C0']
        assert min(grid)==4 and max(grid)==64
        self.grid=grid
        self.template_cpu=cpu

    def model(self,n):
        p=self.profile; tr=p['training']
        assert tr['template']=='B0' and tr['gpu_policy']==tr['cpu_policy']=='ratio'
        lo=max([a for a in self.grid if a<=n] or [min(self.grid)])
        hi=min([a for a in self.grid if a>=n] or [max(self.grid)])
        method=('below' if n<lo else 'above' if n>hi else 'exact' if n==lo else 'interpolation')
        gpu0=(self.grid[lo] if lo==hi else
              math.fsum([self.grid[lo]*(hi-n),self.grid[hi]*(n-lo)])/(hi-lo))
        gpu=gpu0*p['gpu_tdp_W']/tr['source_gpu_tdp_W']
        cap=p['limit_W'] if p['limit_W'] is not None else p['gpu_tdp_W']
        cp=self.template_cpu*sum(p['cpu_tdps_W'])/sum(tr['source_cpu_tdps_W'])
        values=[]
        for factor,run in zip(self.factors,RUNS):
            mult=factor if n>64 and method=='above' else 1.
            pre=gpu*mult
            used=min(pre,cap)
            values.append(dict(scenario=self.code,run=run,N=n,method=method,
                gpu_policy=tr['gpu_policy'],cpu_policy=tr['cpu_policy'],lower=lo,upper=hi,
                original_W=gpu0,migrated_W=gpu,factor=mult,pre_W=pre,
                limit_W=cap,used_W=used,clip_W=pre-used,capped=pre>cap,Cp_W=cp))
        return values

    def bands_check(self):
        keys=set(self.records[0]['table'])
        assert all(set(r['table'])==keys and r['calls']==len(keys) for r in self.records)
        for n in sorted(set(map(int,keys))|{64,65,128,1024}):
            models=self.model(n)
            self.ps[n]=models
            for i,m in enumerate(models):
                observed=str(n) in keys
                self.bands.append(dict(m,observed=observed))
                if not observed:continue
                r=self.records[i]['table'][str(n)]
                keys2=set(r)-{'factor','scenario_pre_W','scenario_W','scenario_capped'}
                assert all(r[k]==self.records[0]['table'][str(n)][k] for k in keys2),(m['run'],n)
                assert r['route']=='extension' and r['native'] is None and r['template']=='B0'
                assert r['scenario_capped'] is m['capped'] and r['factor']==m['factor']
                assert (r['lower_cards'],r['upper_cards'])==(m['lower'],m['upper'])
                assert all(r[k]==m[k] for k in ('N','method','gpu_policy','cpu_policy','limit_W'))
                for x,y in [('card_W','original_W'),('precap_W','migrated_W'),('scenario_pre_W','pre_W'),
                            ('scenario_W','used_W'),('Cp_W','Cp_W')]:
                    self.eq(r[x],m[y],'W',f"{m['run']}/{n}/{x}")

    def jobs_check(self):
        ids=set()
        # Group independently by equipment count, transfer policy, borrowed band and exposure.
        self.jobs={}
        for src,*allrows in zip(rows(self.source/'job_placement.csv.gz'),
                                *(rows(p/'training.csv.gz') for p in self.paths),strict=True):
            j=src['job_id']
            assert j not in ids;ids.add(j)
            n=int(src['allocated_gpus'])
            assert src['template_id']=='pending_training_'+str(n)
            spans=src['slot_runs'].split('|')
            assert len(spans)==int(src['nodes'])
            assert sum(int(s.split(':')[1],16).bit_count() for s in spans)==n,j
            assert len({s.split(':')[0] for s in spans})==len(spans)
            a=datetime.fromisoformat(src['start']);b=datetime.fromisoformat(src['end'])
            left=max(a,self.origin).isoformat();right=min(b,self.end).isoformat()
            duration=int((min(b,self.end)-max(a,self.origin)).total_seconds())
            assert duration>0 and int((b-a).total_seconds())==int(src['sampled_duration_s'])
            self.events[left].append((j,1))
            self.events[right].append((j,-1))
            self.jobs[j]=(n,len(spans))
            for q,m in zip(allrows,self.ps[n],strict=True):
                assert all(q[k]==src[k] for k in ('job_id','start','end','nodes'))
                assert int(q['N'])==n and q['method']==m['method']
                assert int(q['age_open_s'])==max(0,int((self.origin-a).total_seconds()))
                assert int(q['remaining_s'])==max(0,int((b-self.end).total_seconds()))
                assert int(q['remaining_gpu_s'])==int(q['remaining_s'])*n
                card=n*duration;host=len(spans)*duration
                assert int(q['card_s'])==card and int(q['host_s'])==host
                assert int(q['capped_card_s'])==card*m['capped']
                for k,v in [('pre_kWh',card*m['pre_W']),('kWh',card*m['used_W']),('cpu_kWh',host*m['Cp_W'])]:
                    self.eq(q[k],v/3600000,'kWh',f"{m['run']}/{j}/{k}")
                st=self.stats[m['run'],n]
                st['jobs']+=1;st['card_s']+=card;st['host_s']+=host
        assert len(ids)==read(self.source/'input.json')['jobs']
        self.njobs=len(ids)

    def groups(self):
        self.exposure=[]
        for i,(run,rec) in enumerate(zip(RUNS,self.records)):
            stats=defaultdict(Counter)
            for (v,n),row in self.stats.items():
                if run!=v:continue
                card=row['card_s']
                m=self.ps[n][i]
                fields=dict(row,pre_kWh=m['pre_W']*card/3600000,kWh=m['used_W']*card/3600000,
                    capped_card_s=card*int(m['capped']),cpu_kWh=m['Cp_W']*row['host_s']/3600000)
                groupnames=['all',m['method'],'N>64' if n>64 else 'N<=64',f'N={n}',
                            m['gpu_policy']+'/'+m['cpu_policy']]
                if n>64 and m['method']=='above':groupnames.append('N>64_and_above')
                for k in groupnames:stats[k].update(fields)
            ref=stats['all']
            for k in ('all','native','exact','interpolation','below','above','direct',
                      'N>64','N<=64','N>64_and_above','ratio/ratio'):
                st=stats[k]
                x=dict(scenario=self.code,run=run,group=k,jobs=st['jobs'],job_fraction=st['jobs']/ref['jobs'],
                       card_s=st['card_s'],card_h=st['card_s']/3600,card_fraction=st['card_s']/ref['card_s'],
                       host_s=st['host_s'],pre_kWh=st['pre_kWh'],train_gpu_kWh=st['kWh'],
                       energy_fraction=st['kWh']/ref['kWh'],removed_kWh=st['pre_kWh']-st['kWh'],
                       capped_card_s=st['capped_card_s'],cap_fraction_group=st['capped_card_s']/st['card_s']
                       if st['card_s'] else None,cap_fraction_all=st['capped_card_s']/ref['card_s'],
                       trained_cpu_kWh=st['cpu_kWh'])
                self.exposure.append(x)
            for key,row in rec['statistics'].items():
                for col in ('jobs','card_s','host_s','capped_card_s'):
                    assert row[col]==stats[key][col],(key,col)
                for col in ('kWh','pre_kWh','cpu_kWh'):
                    self.eq(row[col],stats[key][col],'kWh',f'{run}/{key}/{col}')
            annual=self.summaries[i]
            assert ref['card_s']==annual['active_gpu_s'] and ref['capped_card_s']==annual['train_capped_s']
            for src,dst in [('kWh','train_gpu_kWh'),('pre_kWh','train_pre_kWh'),('cpu_kWh','train_cpu_kWh')]:
                self.eq(ref[src],annual[dst],'kWh',run+'/jobs/'+src)

    def segments(self):
        # Sweep exact job intervals from the archived business extract; no prediction code.
        running=set();sizes=Counter()
        prev=[None]*3
        self.traces={run:[] for run in RUNS}
        acc=[Counter() for _ in RUNS]
        quarters=[rows(p/'quarter.csv') for p in self.paths]
        cursor=self.first;qstart=cursor;elapsed=0
        changed=[0]*3
        totals=[Counter() for _ in RUNS]
        nseg=0
        def time_delta(a,b):
            return int((datetime.fromisoformat(b)-datetime.fromisoformat(a)).total_seconds())
        for records in zip(*(rows(p/'segments.csv.gz') for p in self.paths),strict=True):
            nseg+=1
            base=records[0]
            t,u=base['start'],base['end']
            dt=time_delta(t,u)
            assert t==cursor and dt==int(base['duration_s'])>0 and elapsed%900+dt<=900
            for j,sign in self.events.pop(t,[]):
                if sign==1:running.add(j)
                else:running.remove(j)
                n,nn=self.jobs[j]
                sizes[n]+=sign
                if not sizes[n]:del sizes[n]
            assert int(base['active_jobs'])==len(running) and base['jobs_sha256']==sig(sorted(running)),t
            assert int(base['active_gpu_s'])==sum(n*v for n,v in sizes.items())*dt
            hosts=sum(self.jobs[j][1] for j in running)
            assert int(base['active_node_s'])==hosts*dt
            self.eq(float(base['train_residual_kW']),hosts*self.rates['Rp_W']/1000,'kW',t+'/Rp')
            self.eq(float(base['train_cpu_kW']),sum(self.ps[self.jobs[j][0]][0]['Cp_W']*self.jobs[j][1]
                     for j in running)/1000,'kW',t+'/Cp')
            cursor=u;elapsed+=dt
            for i,(run,x) in enumerate(zip(RUNS,records)):
                if i:
                    assert all(base[k]==x[k] for k in FIXED),(t,run,'fixed')
                    changed[i]+=x['thermal_after']!=base['thermal_after']
                if not prev[i]:assert json.loads(x['thermal_before'])==self.initial
                else:assert x['thermal_before']==prev[i],(t,run,'thermal continuity')
                prev[i]=x['thermal_after']
                assert float(x['center_valid_s'])==float(x['valid_s'])==dt
                assert 'null'!=prev[i] and not x['reason']
                for k in ('unmet_s','out_band_s','shortfall_kWh'):
                    totals[i][k]+=float(x[k])
                watts={k:float(x[k+'_kW']) for k in POWERS}
                for metric,col in [('train_pre','pre_W'),('train_gpu','used_W')]:
                    expected=math.fsum(n*v*self.ps[n][i][col] for n,v in sizes.items())/1000
                    self.eq(watts[metric],expected,'kW',run+'/'+t+'/'+metric)
                cap=sum(n*v for n,v in sizes.items() if self.ps[n][i]['capped'])*dt
                assert cap==int(x['train_capped_s'])
                a=acc[i]
                a['cap_s']+=cap
                srv=math.fsum(float(x[k+'_kW']) for k in ['train_gpu','infer_gpu','bare','cpu_split',
                                                           'residual_split','direct','whole'])
                it=srv+float(x['shared_kW'])
                center=it/self.site['eta_IT']+(watts['cooling']+watts['aux'])/self.site['eta_nonIT']
                self.eq(srv,watts['server'],'kW',run+'/'+t+'/server')
                self.eq(it,watts['it'],'kW',run+'/'+t+'/it')
                self.eq(center,watts['center'],'kW',run+'/'+t+'/efficiency')
                self.eq(it+watts['cooling']+watts['aux']+watts['loss'],watts['center'],'kW',run+'/'+t+'/balance')
                for k,w in watts.items():a[k]+=w*dt/3600
                if not elapsed%900:
                    q=next(quarters[i])
                    assert q['start']==qstart and q['end']==u and int(q['duration_s'])==900
                    assert float(q['center_valid_s'])==900 and int(q['train_capped_s'])==a['cap_s']
                    for k in POWERS:self.eq(a[k],q[k+'_kWh'],'kWh',run+'/'+qstart+'/'+k)
                    self.traces[run].append((qstart,tuple(float(q[k+'_kWh']) for k in POWERS)))
                    a.clear()
            if not elapsed%900:qstart=cursor
        assert all(next(q,None) is None for q in quarters)
        assert elapsed==self.seconds and cursor==self.last
        assert all(t==self.last for t in self.events)
        for j,s in self.events.get(self.last,[]):
            assert s==-1
            running.remove(j)
        assert not running and all(changed[1:])
        for i,p in enumerate(self.paths):
            timing=read(p/'timing_0.json')
            assert timing['calls']['bound_points']==nseg and timing['calls']['unavailable_state_fallbacks']==0
            assert json.loads(prev[i])['start']==self.last
            for k in ('unmet_s','out_band_s'):
                assert totals[i][k]==self.summaries[i][k],(p.name,k)
            self.eq(totals[i]['shortfall_kWh'],self.summaries[i]['shortfall_kWh'],'kWh',p.name+'/shortfall')
        self.differ=dict(zip(RUNS,changed));self.nseg=nseg

    def compare(self):
        self.comparison=[]
        baseline=self.summaries[0]
        at=f'{self.origin.year:04d}-07-01T14:00:00+08:00'
        ts=[t for t,_ in self.traces['base']]
        designated=ts.index(at)
        p0=[4*v[-1] for _,v in self.traces['base']]
        for run,s in zip(RUNS,self.summaries):
            trace=self.traces[run]
            assert [t for t,_ in trace]==ts and len(ts)*900==self.seconds
            data=dict(scenario=self.code,run=run,factor=self.records[RUNS.index(run)]['factor'])
            for i,k in enumerate(POWERS):
                col=k+'_kWh'
                v=math.fsum(z[i] for t,z in trace)
                self.eq(v,s[col],'kWh',run+'/annual/'+k)
                data[col]=v
                data[k+'_change_kWh']=v-baseline[col]
                data[k+'_change_pct']=100*(v/baseline[col]-1)
            values=[4*v[-1] for t,v in trace]
            peak=max(values);j=values.index(peak)
            self.eq(peak,s['peak_15m_kW'],'kW',run+'/peak')
            assert s['peak_15m_ties']==values.count(peak) and s['peak_15m_at']==ts[j]
            pue=data['center_kWh']/data['it_kWh']
            self.eq(pue,s['pue'],'ratio',run+'/pue')
            difference=[v-w for v,w in zip(values,p0,strict=True)]
            k=max(range(len(difference)),key=lambda i:abs(difference[i]))
            item=next(v for v in self.exposure if v['run']==run and v['group']=='N>64_and_above')
            data.update(peak_15m_kW=peak,peak_at=ts[j],peak_ties=values.count(peak),
                        peak_change_kW=peak-max(p0),peak_change_pct=100*(peak/max(p0)-1),
                        max_abs_same_window_kW=abs(difference[k]),signed_at_max_abs_kW=difference[k],
                        max_abs_at=ts[k],largest_signed_kW=max(difference),
                        smallest_signed_kW=min(difference),designated_at=at,
                        designated_change_kW=difference[designated],
                        at_base_peak_change_kW=difference[p0.index(max(p0))],
                        pue=pue,pue_change=pue-baseline['pue'],pue_change_pct=100*(pue/baseline['pue']-1),
                        clipped_kWh=data['train_pre_kWh']-data['train_gpu_kWh'],
                        capped_card_s=s['train_capped_s'],cap_fraction=s['train_capped_s']/s['active_gpu_s'],
                        affected_jobs=item['jobs'],affected_card_h=item['card_h'],
                        affected_gpu_kWh=item['train_gpu_kWh'],affected_card_fraction=item['card_fraction'],
                        affected_energy_fraction=item['energy_fraction'],
                        unmet_s=s['unmet_s'],out_band_s=s['out_band_s'],shortfall_kWh=s['shortfall_kWh'],
                        energy_complete=s['energy_complete'])
            self.comparison.append(data)

    def run(self):
        self.open();self.bands_check();self.jobs_check();self.groups();self.segments();self.compare()
        return dict(status='PASS',sources=self.seals,traces=3,jobs=self.njobs,quarters=self.seconds//900,
                    segments=self.nseg,thermal_states_differing_from_base=self.differ,fixed=self.fixed,
                    counts=dict(self.counts),errors=self.errors)


def main(out,write,wait_s=0):
    deadline=time.monotonic()+wait_s
    info={}
    tables={name:[] for name in ('exposure','comparison','bands')}
    for code in 'AB':
        while not all((NEW/'results'/code/run/'seal.json').is_file() for run in RUNS):
            if time.monotonic()>deadline:raise RuntimeError('unsealed runs: '+code)
            time.sleep(5)
        test=Comparison(code);info[code]=test.run()
        for name,v in tables.items():v.extend(getattr(test,name))
        print(code,'verified',test.nseg,'segments x 3',flush=True)
    result={'check.json':(json.dumps(dict(status='PASS',frozen=False,scope='J15 planning stress audit',
             cases=info),indent=2,allow_nan=False)+'\n').encode()}
    for name,v in tables.items():
        f=io.StringIO(newline='')
        w=csv.DictWriter(f,fieldnames=list(v[0]),lineterminator='\n')
        w.writeheader();w.writerows(v)
        result[name+'.csv']=f.getvalue().encode()
    if write:
        if not out.resolve().is_relative_to(NEW):raise ValueError('output outside Step2')
        out.mkdir(parents=True,exist_ok=False)
    for name,blob in result.items():
        if write:(out/name).write_bytes(blob)
        else:assert (out/name).read_bytes()==blob,name
    print('J15 PASS',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=NEW/'audit/stress')
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--wait-s',type=int,default=0,help='Optional bounded wait for seal files during study')
    args=parser.parse_args()
    main(args.out,args.write,args.wait_s)
