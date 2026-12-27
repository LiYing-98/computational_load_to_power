"""Additional simultaneous & rounding sensitivity checks. No import from the estimator."""
from verify_base import *
from verify_capacity import supply,ac,data
from functools import lru_cache

def alignment():
    z=readtab('tests/clock.csv');inpt=key(A('coincidence'),'run_id','step')
    test('timing.count',len(z)==240 and len(inpt)==120 and len(A('coincidence_mask'))==391)
    for a in z:
        r=inpt[a['job'],a['step']]
        near('timing.from_native_W',r[a['channel']],a['independent_W'],tol='1e-6')
        near('timing.valid',r['valid_us'],a['valid_us'],tol='0')
    # Derive all scenarios from these independently integrated native means.
    red=key(z,'job','step','channel')
    ids=sorted({i[0]for i in red});grid=key(T('clock_windows'),'scale','at_q','condition')
    totals=key(T('clock_summary'),'scale','condition','reserve_W')
    for name,n,step in [('civil_q15',1,1),('civil_hour',4,4),('civil_rolling',4,1),('civil_6h',24,24)]:
        cal=defaultdict(list)
        for i in range(0,25-n,step):
            weights=[D(red[ids[0],str(k),'G_W']['valid_us'])/1000000 for k in range(i,i+n)]
            base={}
            for job in ids:
                base[job]=[weighted([D(red[job,str(k),v]['independent_W'])for k in range(i,i+n)],weights)for v in ['G_W','Cp_W']]
            for cond,u in [('Rp240',None),('U81',81),('U88.5',D('88.5')),('U141',141)]:
                vals={j:g+c+240 if u is None else supply('HPE',g,c,u) for j,(g,c)in base.items()}
                known=[sum(z)for z in base.values()]
                p=2*sum(vals.values());peak=max(vals.values());s=sum(weights)
                cal[cond].append((p,peak,s,max(known),avg(known)))
                v=grid[name,str(i),cond]
                fields('timing.batch',v,dict(valid_s=s,batch_W=p,max_node_W=peak,mean_known_W=avg(known),peak_known_W=max(known),
                  batch_kWh=p*s/3600000 if name!='civil_rolling'else None,**{j+'_W':q for j,q in vals.items()}),tol='1e-6')
        for cond,points in cal.items():
            for h in [0,40]:
                a=totals[name,cond,str(h)];n_batch=sum(p+10*h>30000 for p,*_ in points)
                n_host=sum(z[1]+h>3000 for z in points)
                fields('timing.result',a,dict(n=len(points),over_batch=n_batch,over_any=n_host,batch_pass_but_node_over=n_host-n_batch,
                    peak_batch_kW=max(z[0]for z in points)/1000,peak_node_W=max(z[1]for z in points),
                    total_kWh=sum(z[0]*z[2] for z in points)/3600000 if name!='civil_rolling'else None,
                    Rp_batch_cap_W=floor(3000-h-max(z[4]for z in points)),Rp_each_cap_W=floor(3000-h-max(z[3]for z in points))),tol='1e-6')
    test('timing.result',len(grid)==208 and len(totals)==32)

def perturb(win):
    # Raw Delta test readings in hundredths (D12) and integer watts (D54).
    ratio={12:[(30189,32710),(60339,63860),(150535,158120),(299759,319700)],
           54:[(302,326),(604,637),(1507,1583),(3003,3205)]}
    @lru_cache(None)
    def forward(f,k,w,mode):
        if mode=='use_ratio':
            points=[(D(u)/(100 if k==12 else 1),D(u)/a)for u,a in ratio[k]]
            for (l,u),(r,v)in zip(points,points[1:]):
                if l<=w<=r:return w*(r-l)/((r-w)*u+(w-l)*v)
            raise ValueError('ratio unsupported')
        base=ac(f,k,w)
        offset={'eff_up':D(1)/20000,'eff_down':-D(1)/20000}.get(mode,0)
        return w/(w/base+offset)
    for r in T('precision'):
        mode=r['mode'];u=D(r['U_W']);f=r['family'];h=D(r['reserve_W'])
        share={'skew55':55,'skew60':60}.get(mode,50);p=[];q=[]
        for _,_,g,c,_ in win[r['scale']]:
            q.append(supply(f,g,c,u));p.append(forward(f,12,c+u,mode)+forward(f,54,g*share/100,mode)+forward(f,54,g*(100-share)/100,mode))
        fields('PSU.precision',r,dict(peak_W=max(p),delta_peak_W=max(p)-max(q),margin_batch_W=30000-(max(p)+h)*10,
              jobs=int(30000//(max(p)+h)),supported=len(p),over=sum(z+h>3000 for z in p),
              changed_windows=sum((v+h<=3000)!=(w+h<=3000)for v,w in zip(p,q))))
    small={(j,int(i)):(g,c,t)for j,i,g,c,t in win['q15']}
    for r in T('order'):
        x=[small[r['run_id'],int(r['start_q'])+j]for j in range(4)];f=r['family'];u=D(r['U_W'])
        w=[t for g,c,t in x];a=weighted([supply(f,g,c,u)for g,c,t in x],w)
        b=supply(f,weighted([z[0]for z in x],w),weighted([z[1]for z in x],w),u)
        fields('PSU.order',r,dict(post_average_W=a,pre_average_W=b,delta_W=a-b,over_changed=(a>3000)!=(b>3000),
            over_40_changed=(a>2960)!=(b>2960)))

def provenance():
    src=key(A('sources'),'source_id')
    for d in ['labels','components','registry','transfer','priority','frozen','error_budget','bundles','dimm_options','bouza_diagnostic']:
        for r in T(d):test('provenance.keys',set(r['source_id'].split('|'))<=src.keys(),r['source_id'])
    for r in A('prior47'):test('provenance.keys',set(r['source_ids'].split('|'))<=src.keys())
    test('provenance.keys',len(src)==62 and len(A('leads'))==13 and len(A('queries'))==250)
    for s in src.values():test('provenance.keys',all(s[v] for v in ['family','kind','title','url_or_path','locator','version','license','limitations']))
    notice=(P/'audit/NOTICE.md').read_text(encoding='utf-8-sig')
    test('provenance.license','10.7799/3025227'in notice and '10.7799/3023270'in notice)
    test('provenance.license',len(A('notice_check'))==14 and all(z['found']==z['same_text']=='true'for z in A('notice_check')))
    test('provenance.license',not any(x.suffix.lower()in ('.log','.parquet','.part','.zip','.exe','.docx')for x in P.rglob('*')if x.is_file()))
    pins=key(A('pins'),'path');before=ri('reproducibility/before.json');fixed=ri('reproducibility/fixed_before.json')
    test('provenance.pins',len(pins)==665 and before['counts']=={'EXACT':663,'DIFFERENT':2} and fixed['counts']=={'EXACT':665})
    for p,z in pins.items():
        test('provenance.pins',fixed['files'][p]['actual_sha256']==z['sha256'])
    for v in A('bindings')+A('old_paths'):test('provenance.pins',v['sha256']==pins[v['path']]['sha256'])
    gate=ri('tests/gate.json')
    test('external.gate',gate['status']=='PASS'and len(gate['records'])==gate['passed']==gate['checks']==32 and sha('prototype/run.py')==gate['entry_sha256'])
    for r in gate['records']:
        response=json.loads(r['stdout'])
        test('external.gate',r['passed']and r['exit']==0 and not r['stderr']and response['approved']is False and
                 response['verified']is False and response['synthetic']is True)
