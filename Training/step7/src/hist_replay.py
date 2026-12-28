"""Pair prior archives on the Step5 joint support. No fitted parameters."""
import struct,json,hashlib
from decimal import Decimal
from math import fsum
from statistics import mean
from hist_lock import paths,rows,keyed,by,save,digest,near,ids,A,M,C,P,Q

U=10**6; T=900*U
def us(s):return round(Decimal(s)*U)
def clip(mask,a,z):
    return [(max(a,s),min(z,e)) for s,e in mask if s<z and e>a]
def width(mask):return sum(e-s for s,e in mask)
def sha(mask):
    return hashlib.sha256(b''.join(struct.pack('<qq',s,e) for s,e in mask)).hexdigest()
def evaluate(seq,mask):
    weights=[]; total=Decimal(0);fb=Decimal(0)
    for r in seq:
        d=width(clip(mask,Decimal(r['start_s'])*U,Decimal(r['end_s'])*U))
        weights.append(float(d)*float(r['W_per_node']));total+=d
        if r['fallback']=='1': fb+=d
    assert total==width(mask)>0
    return fsum(weights)/float(total),float(fb/U)
def masks(B):
    out={}
    for i,rr in by(rows(B/(C+'results/meter/masks.csv'),mask='joint'),'run_id').items():
        a=sorted((int(t['start_us']),int(t['end_us'])) for t in rr)
        assert all(x<y for x,y in a) and all(j<=k for (_,j),(k,_) in zip(a,a[1:]))
        out[i]=a
    return out
def execute(B,D):
    R=D/'results';H=D/'audit'
    for fn,h in json.loads((H/'hist_lock.json').read_text()).items():assert digest(H/fn)==h
    fp=keyed(rows(H/'hist_folds.csv'),'run_id','method')
    ev=by(rows(H/'hist_events.csv'),'run_id','method')
    mask=masks(B)
    q=by(rows(B/(Q+'audit/quarter.csv')),'run_id')
    hosts=by(rows(B/(Q+'audit/host_q.csv')),'run_id','i')
    jobs=keyed(rows(B/(Q+'results/runs.csv')),'run_id')
    runs=keyed(rows(B/(Q+'audit/prior_runs.csv')),'run_id')
    cobs=keyed(rows(B/(P+'audit/support.csv')),'run_id','start_s')
    cp=keyed((r for r in rows(B/(P+'results/windows.csv'),scheme='prior',view='native',branch='direct')
              if r['policy'] in ('C1','C3B300')),'run_id','policy','start_s')
    keys={r['windows_key'] for r in fp.values() if r['windows_key']}
    gl=keyed((r for r in rows(B/(A+'windows.csv')) if r['prediction_id'] in keys and r['domain']=='node4_mean' and
              r['clock']=='relative' and float(r['origin_s'])==0 and float(r['scale_s'])==900 and 'primary' in r['slice'].split('|') and
              r['eligible']=='1' and r['tail']=='0'),'prediction_id','start_s')
    gs=keyed(rows(B/(M+'paired_windows.csv'),protocol='prior',origin_s='0',eligible='1'),'run_id','method','start_s')
    assert mask.keys()==jobs.keys()==q.keys()==runs.keys()
    obs=[];checks=[];windows=[];coverage=[];hours=[];gaps=[]
    for i,j in sorted(jobs.items()):
        n=int(j['m']); cfg=j['configuration']; b=cfg.split('-')[0];term=j['terminal'];cohort=term.lower()
        assert cfg==fp[i,'F']['configuration']==runs[i]['configuration'] and term==runs[i]['state']
        assert len(set(ids(j['hosts'])))==n==int(runs[i]['job_nodes']) and cohort in ('completed','cancelled')
        joint=fp[i,'F']['direct']=='1' and fp[i,'C1']['direct']=='1'
        branches=(['F+C1','H+C1','S+C1','S+C3B300'] if b=='LoRA' else ['F+C1','matched+C1','blocks+C1'])
        nom=0;valid=0;qcount=0;tails=0
        for t in sorted(q[i],key=lambda k:int(k['i'])):
            a=int(t['start_us']);z=a+int(t['nominal_us']);idx=t['i'];sk=str(a//U)
            assert nom==a==int(idx)*T and n==int(t['nodes']) and t['state']==term
            assert not t['N_W'] and int(t['matched_meter_nodes'])==0
            nom=z; seg=clip(mask[i],a,z);du=width(seg);valid+=du;h=sha(seg)
            assert du==int(t['GC_proxy_us'])>0 and h==t['mask_sha256']
            g=float(t['G_W_per_node']);c=float(t['C_proxy_W_per_node'])
            host=hosts[i,idx]
            assert sorted(r['host_alias'] for r in host)==ids(j['hosts'])
            assert all(int(r['GC_proxy_us'])==du and r['status']==t['status'] for r in host)
            near(mean(float(r['G_W']) for r in host),g);near(mean(float(r['C_proxy_W']) for r in host),c)
            obs.append(dict(run_id=i,configuration=cfg,terminal=term,nodes=n,start_us=a,end_us=z,valid_us=du,
                            mask_sha256=h,status=t['status'],G_W=g,Cp_W=c,K_W=g+c,host_count=len(host),joint_prior=int(joint)))
            if t['status']=='short_tail':
                assert z-a<T
                tails+=1;continue
            qcount+=1
            assert t['status']=='candidate' and du>=855*U and z-a==T
            mn=min(width(clip(seg,s,s+60*U)) for s in range(a,z,60*U))
            assert mn>=57*U
            cr=cobs[i,sk]
            assert cr['support_sha256']==h and int(cr['valid_us'])==du and int(cr['node_count'])==n and cr['business']==b
            assert int(cr['joint_fragments'])==len(seg) and us(cr['end_s'])==z
            near(cr['observed_W'],c)
            pred={}
            for method in sorted(set(p for s in branches for p in s.split('+'))):
                r=fp[i,method]
                if not int(r['direct']):continue
                w,fb=evaluate(ev[i,method],seg);part=r['part']
                if part=='Cp':
                    ref=cp[i,method,sk]
                    assert ref['support_sha256']==h and int(ref['valid_us'])==du and int(ref['node_count'])==n and ref['business']==b
                    assert ref['params_id']==r['params_id'] and ref['fold']==r['prior_id'] and ref['executed']==method
                    assert us(ref['head_valid_s'])==width(clip(seg,0,300*U))
                    wr,yr,yo=ref['predicted_W'],ref['observed_W'],c
                elif b=='SD':
                    ref=gs[i,r['actual'],sk]
                    assert int(ref['cards'])==4*n and ref['corrected_rep']==r['representative'] and int(ref['n_minutes'])==15
                    assert us(ref['corrected_fallback_s'])==us(str(fb))
                    wr,yr,yo=ref['corrected_pred_W4'],ref['actual_W4'],g
                else:
                    ref=gl[r['windows_key'],sk]
                    assert ref['target_key']==i
                    wr,yr,yo=ref['predicted_W'],ref['actual_W'],g
                assert us(ref['valid_s'])==du and us(ref['end_s'])==z
                if part=='G': assert us(ref['min_minute_s'])==mn
                near(yr,yo);near(wr,w)
                checks.append(dict(run_id=i,configuration=cfg,part=part,method=method,start_us=a,end_us=z,mask_sha256=h,
                       valid_us=du,min_minute_us=mn,fragments=len(seg),hosts=n,archive_id=r['windows_key'] or r['prior_id'],
                       observed_delta_W=yo-float(yr),integrated_delta_W=w-float(wr),archive_pred_W=wr,replayed_W=w,fallback_s=fb))
                pred[method]=(w,fb)
            if not joint:continue
            for branch in branches:
                gm,cm=branch.split('+');ff=fp[i,gm];cc=fp[i,cm]
                gw,fb=pred[gm];cw,_=pred[cm]
                ek=gw+cw-(g+c);eg=gw-g;ec=cw-c
                assert abs(ek-eg-ec)<1e-9
                windows.append(dict(run_id=i,configuration=cfg,terminal=term,cohort=cohort,branch=branch,
                   representative=ff['representative'] if gm in ('matched','blocks') else '',gpu_request=gm,cpu_fold=cc['prior_id'],
                   start_us=a,end_us=z,valid_us=du,mask_sha256=h,nodes=n,observed_G_W=g,predicted_G_W=gw,
                   observed_Cp_W=c,predicted_Cp_W=cw,observed_K_W=g+c,predicted_K_W=gw+cw,error_K_W=ek,
                   error_group_kWh=ek*n*du/3.6e12,fallback_s=fb,eligible=1,reason='template_exhausted' if fb else '',
                   gpu_actual=ff['actual'],cpu_policy=cm,params_id=cc['params_id'],error_G_W=eg,error_Cp_W=ec,
                   observed_group_kW=(g+c)*n/1000,predicted_group_kW=(gw+cw)*n/1000,error_group_kW=ek*n/1000,
                   phase='zero_proxy' if gm not in ('F','H') else 'constant',min_minute_us=mn,
                   signed_alignment='same' if eg*ec>0 else 'opposite' if eg*ec<0 else 'zero',
                   cancelled_abs_W=abs(eg)+abs(ec)-abs(ek),abs_relative_error=abs(ek)/(g+c) if g+c else ''))
        assert tails==1 and valid==width(mask[i])==us(j['valid_s']) and qcount==int(j['qual_q'])==int(runs[i]['job_q'])
        assert qcount//4==int(j['qual_h'])
        if nom% (4*T):
            gaps.append(dict(run_id=i,configuration=cfg,start_us=qcount//4*4*T,complete_quarters=qcount%4,
                missing_qualified_quarters=4-qcount%4,tail_us=nom-qcount*T,reason='incomplete_relative_hour'))
        for req in ['observed','C1']+(['C3B300'] if b=='LoRA' else [])+branches:
            which=[] if req=='observed' else req.split('+')
            missing=[fp[i,m] for m in which if fp[i,m]['direct']!='1']
            reason='|'.join(r['part']+'_'+(r['reason'] or r['archived_fallback']) for r in missing)
            status='direct' if not missing else 'fallback_excluded' if all(r['archived_fallback']=='fallback' for r in missing) else 'abstain'
            for scale,count in [(900,qcount),(3600,qcount//4)]:
                fb=fsum(t['fallback_s'] for t in windows if t['run_id']==i and t['branch']==req and t['end_us']<=count*scale*U)
                coverage.append(dict(run_id=i,configuration=cfg,terminal=term,cohort=cohort,scale_s=scale,requested=req,
                       eligible=int(not missing and count>0),reason='|'.join(x for x in (reason,'' if count else 'incomplete_hour') if x),
                       source='Step6_exp2' if not which else 'Step5_revision' if len(which)==1 else 'Step4_prior+Step5_prior+Step6_exp2',
                       clock_basis='relative_record_origin',known_at='unverified',status=status,requested_windows=count,
                       eligible_windows=0 if missing else count,template_fallback_valid_s=fb,
                       cpu_history_status=fp[i,'C1']['archived_fallback'] or 'direct',nodes=n))
    for (i,br,hidx),rr in by(({**v,'h':v['start_us']//(4*T)} for v in windows),'run_id','branch','h').items():
        if len(rr)<4:continue
        assert [v['start_us'] for v in rr]==[(hidx*4+k)*T for k in range(4)]
        du=sum(v['valid_us'] for v in rr)
        def avg(attr):return fsum(v['valid_us']*v[attr] for v in rr)/du
        t=rr[0].copy();t.pop('h')
        t.update(end_us=rr[-1]['end_us'],valid_us=du,mask_sha256=sha(clip(mask[i],t['start_us'],rr[-1]['end_us'])),
                 fallback_s=fsum(v['fallback_s'] for v in rr),error_group_kWh=fsum(v['error_group_kWh'] for v in rr),
                 min_minute_us=min(v['min_minute_us'] for v in rr))
        for key in t:
            if key.endswith(('_W','_kW')) and key!='cancelled_abs_W': t[key]=avg(key)
        p=t['error_G_W']*t['error_Cp_W'];ek=t['error_K_W']
        assert abs(ek-t['error_G_W']-t['error_Cp_W'])<1e-9
        t.update(signed_alignment='same' if p>0 else 'opposite' if p<0 else 'zero',
                 cancelled_abs_W=abs(t['error_G_W'])+abs(t['error_Cp_W'])-abs(ek),
                 reason='template_exhausted' if t['fallback_s'] else '',abs_relative_error=abs(ek)/t['observed_K_W'] if t['observed_K_W'] else '')
        hours.append(t)
    for f,data in [(H/'hist_alignment.csv',checks),(R/'hist_observations.csv',obs),(R/'coverage.csv',coverage),
                   (R/'windows.csv',windows),(R/'hist_hours.csv',hours),(H/'hist_missing_hours.csv',gaps)]:save(f,data)
    # The earlier C0/C1/C2 names here belong to the previous GPU study.
    prior3=by(rows(B/'step3/revision/results/donors.csv',split='prior',scope='same',allowed='1'),'target_id')
    for i in jobs:
        assert sorted(t['donor_id'] for t in prior3[i])==ids(fp[i,'F']['donors'])
    old=keyed(({**t,'a':us(t['start_s'])} for t in rows(B/(A+'fit/prior_windows.csv'))),'run_id','method','a')
    overlap=[]
    for t in checks:
        if t['part']!='G' or t['method'] not in ('F','H','S'):continue
        i=t['run_id'];m={'F':'C0','H':'C1','S':'C2'}[t['method']]
        o=old[i,m,t['start_us']]
        assert us(o['valid_s'])==t['valid_us'] and us(o['end_s'])==t['end_us'] and int(o['n_nodes'])==t['hosts']
        near(o['expected_W'],t['replayed_W']);near(o['generated_W'],t['replayed_W'])
        if t['configuration'].startswith('LoRA'):
            assert o['window_id']==gl[t['archive_id'],str(t['start_us']//U)]['window_id']
        overlap.append(dict(run_id=i,configuration=t['configuration'],step3_prior_same_donors=len(prior3[i]),
                  start_us=t['start_us'],method=t['method'],old_gpu_label=m,original_window_id=o['window_id'],
                  replay_minus_expected_W=t['replayed_W']-float(o['expected_W']),
                  replay_minus_generated_W=t['replayed_W']-float(o['generated_W'])))
    save(H/'hist_prior_check.csv',overlap)
    print(len(obs),'support intervals',len(checks),'reintegrations',len(windows),'quarter-branch rows',len(hours),'hour-branch rows')
if __name__=='__main__':execute(*paths()[:2])
