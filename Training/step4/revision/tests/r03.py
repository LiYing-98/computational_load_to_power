"""R03 independent path. Start from Step3 minute and run tables, not R03 matching or scoring."""
import argparse,csv,hashlib,sys,statistics as st,math,collections,importlib.util
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
a=p.parse_args()
S=Path(__file__).resolve().parents[1];O=a.out.resolve();R=a.repo.resolve()
assert O==S or S/'.runtime' in O.parents
B=O/'results/r03';D=R/'Training/step3'
def load(p):
    with p.open('r',encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def write(p,rows):
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def indexed(p):return {r['run_id']:r for r in load(p)}
checks=[]
def verify(scope,protocol,keys,old,new,alt,unit,tol,details,path):
    d=abs(new-alt)
    checks.append(dict(check_id='R03_%03d'%(len(checks)+1),task='R03',scope=scope,protocol=protocol,keys=keys,
                baseline_value=old,revised_value=new,independent_value=alt,units=unit,tolerance=tol,difference=d,
                result='PASS' if d<=tol else 'FAIL',explanation=details,evidence=path))
def run():
    config={k:z for k,z in indexed(D/'revision/results/jobs.csv').items() if z['quality']=='PASS_MAIN' and z['source']=='X04'}
    calib={k:float(z['mean_W']) for k,z in indexed(D/'results/runs.csv').items() if k in config}
    minutes=collections.defaultdict(list)
    for r in load(D/'results/observed.csv'):
        if r['run_id'] in config and r['protocol']=='A' and r['scale_s']=='60' and r['origin_s']=='0':
            minutes[r['run_id']].append((float(r['start_s']),float(r['end_s']),float(r['valid_s']),float(r['actual_W'])))
    obs={};total={}
    for k,m in minutes.items():
        m.sort();assert all(u[1]==v[0] for u,v in zip(m,m[1:])) and m[0][0]==0
        total[k]=sum(v for _,_,v,w in m),sum(v*w for _,_,v,w in m)
        z={}
        for j in range(0,len(m),15):
            t=m[j:j+15]
            if len(t)==15 and all(hi-lo==60 and sec>=57 for lo,hi,sec,w in t):
                sec=sum(x[2] for x in t);z[t[0][0]]=(sum(x[2]*x[3] for x in t)/sec,sec)
        obs[k]=z
    lora={k:z for k,z in config.items() if z['task']=='lora'}
    qlora={k:z for k,z in config.items() if z['task']=='qlora'}
    dims=['hardware','active_cards','model','batch','microbatch','accum','seq_or_resolution','dp','tp','pp']
    pairs=[(k,j) for k,x in lora.items() for j,y in qlora.items() if all(x[d] and x[d]==y[d] for d in dims)]
    got={(r['run_lora'],r['run_qlora'],int(r['first_removed'])):r for r in load(B.parent/'r03_pairs.csv')}
    verify('pairs','without_power','exact_keys','',len(set(pairs)^set((k,l) for k,l,z in got)),0,'pairs',0,'Step3 逐字段交叉匹配','results/r03/manifest.csv')
    pair_summ=list(load(B/'pair_summary.csv'))
    for cut in [0,1]:
        diff=[];delta=[];bins=0
        for k,j in pairs:
            windows=sorted(set(obs[k])&set(obs[j]))[cut:]
            r=got[k,j,cut];assert len(windows)==int(r['common_windows'])
            if not windows:continue
            bins+=len(windows)
            v=st.mean(obs[j][l][0]-obs[k][l][0] for l in windows)
            diff.append(v);delta.append(abs(float(r['diff_W4'])-v))
        q=next(r for r in pair_summ if r['by']=='all' and int(r['first_removed'])==cut)
        for label,val,tol,unit in [('n_scored',len(diff),0,'pairs'),('positive',sum(v>1e-5 for v in diff),0,'pairs'),('n_windows',bins,0,'windows'),
                                   ('mean_W4',st.mean(diff),1e-6,'W4'),('median_W4',st.median(diff),1e-6,'W4')]:
            verify('pairs','remove_first_'+str(cut),label,'',float(q[label]),val,unit,tol,'Step3 分钟重新聚合，逐对同窗先作差','results/r03/pair_summary.csv')
        verify('pairs','remove_first_'+str(cut),'max_difference','',max(delta),0,'W4',1e-6,'逐对均差最大偏差','results/r03_pairs.csv')
    p0={(r['protocol'],r['run_id'],r['branch']):r for r in load(B/'sealed.csv')}
    score={(r['protocol'],r['run_id'],r['branch']):r for r in load(B/'scores.csv')}
    compared=list(load(B.parent/'r03_comparisons.csv'))
    alternate=[];deltas=collections.defaultdict(list)
    for mode in ['same','exclude_model']:
        for k,x in config.items():
            pool=[j for j,y in config.items() if j!=k and x['hardware']==y['hardware'] and x['active_cards']==y['active_cards'] and (mode=='same' or x['model']!=y['model'])]
            coarse=[j for j in pool if (config[j]['task']=='full')==(x['task']=='full')]
            exact=[j for j in pool if config[j]['task']==x['task']]
            for modell,h in [('B0',pool),('B1',coarse or pool),('add_method',exact or coarse or pool)]:
                key=mode,k,modell;r=p0[key];z=score[key];assert h and set(h)==set(r['donor_ids'].split('|'))
                mu=st.mean(calib[j] for j in h)
                val=list(obs[k].values());sec=sum(v for y,v in val)
                sd=sum((mu-y)*v for y,v in val);ad=sum(abs(mu-y)*v for y,v in val)
                summary=dict(valid_s=sec,card_h=4*sec/3600,mae_W4=ad/sec,sum_abs_kWh=ad/3.6e6,net_abs_kWh=abs(sd)/3.6e6,
                             visible_abs_kWh=abs(mu*total[k][0]-total[k][1])/3.6e6,pred_W4=mu)
                assert len(val)==int(z['n_windows'])
                for f,v in summary.items():deltas[mode,f].append(abs(float(z[f])-v))
                alternate.append(dict(protocol=mode,run_id=k,method=x['task'],gpu=x['hardware'],branch=modell,n_history=len(h),n_windows=len(val),**summary))
        for (p,f),values in deltas.items():
            if p!=mode:continue
            unit=f.split('_')[-1]
            verify('prediction',mode,'max_delta_'+f,'',max(values),0,unit if f!='card_h' else 'GPU_h',1e-6 if unit=='W4' else 1e-9,
                   'Step3 独立划分与分钟积分，含尾窗全可见按全时段求差','results/r03/independent.csv')
        for cohort in ('lora','qlora','peft','full','all'):
            keep=lambda x:x['protocol']==mode and (x['method']==cohort or cohort=='all' or cohort=='peft' and x['method']!='full')
            v0={x['run_id']:x['mae_W4'] for x in alternate if keep(x) and x['branch']=='B1'}
            v1={x['run_id']:x['mae_W4'] for x in alternate if keep(x) and x['branch']=='add_method'}
            gain=[v0[k]-v1[k] for k in v0]
            row=next(r for r in compared if r['protocol']==mode and r['cohort']==cohort and r['group']=='all' and r['metric']=='mae_W4' and r['reference']=='B1' and r['candidate']=='add_method' and r['weighting']=='job')
            verify('classification',mode,cohort,row['mean_ref'],float(row['mean_candidate']),st.mean(v1.values()),'W4',1e-6,
                   '原基准粗类与修订单加方法，用 Step3 同模型排除或同档留一核对','results/r03_comparisons.csv')
            verify('classification',mode,cohort+'_gain','',float(row['mean_gain']),st.mean(gain),'W4',1e-6,
                   '逐作业配对，基准减候选','results/r03_comparisons.csv')
    write(B/'independent.csv',alternate)
    audit=list(load(O/'audit/r03_isolation.csv'))
    verify('isolation','all','masked_output','',sum(r['masked_digest']!=r['original_digest'] or r['same_output']!='1' for r in audit),0,
          'mismatches',0,'逐折核对摘要，遮蔽和篡改分别测试','audit/r03_isolation.csv')
    assert len(audit)==len(p0)==976
    # Exercise the actual common-window function, then independently derive the expected set.
    spec=importlib.util.spec_from_file_location('R03engine',S/'src/r03.py');eng=importlib.util.module_from_spec(spec);spec.loader.exec_module(eng)
    def sample(i):return {k:{'eligible':int(k in i),'end_s':k+1} for k in [1,2,3,4]}
    toy=eng.common(sample([1,2,4]),sample([2,3,4]))
    verify('D03','toy','keep=2,4','',int(toy==[2,4] and toy[1:]==[4]),1,'boolean',0,'先求共同窗再删首，共同条件按原位置取交集','tests/r03.py')
    base={'business':'language_peft','method':'lora'}
    unknown=eng.project({'sample':(base,710)},dict(base,method='qlora'),'add_method')
    verify('fallback','toy','empty_method','',int(unknown['level_W4']==710 and unknown['fallback']=='method=empty'),1,'boolean',0,
           '方法无同值，按粗类回退','tests/r03.py')
    empty=eng.project({},base,'add_method')
    verify('fallback','toy','empty_pool','',int(empty['level_W4']=='' and empty['abstain']=='empty_pool'),1,'boolean',0,'无历史不静默估零','tests/r03.py')
    # Also compare unrounded published rows on the original same split, including contextual B2 and B3.
    arch={r['prediction_id']:float(r['value']) for r in load(R/'Training/step4/results/scores.csv') if r['prediction_id'].startswith('same-X04_') and r['scale_s']=='900' and r['slice']=='primary' and r['status']=='ok'}
    errors=[abs(float(r['mae_W4'])-arch[f'same-{k}-{b}-F']) for (m,k,b),r in score.items() if m=='same']
    verify('reference','same','max_step4_score_delta',0,max(errors),0,'W4',1e-6,'五个 F 分支 610 条对照原主窗评分','results/r03/scores.csv')
    write(O/'audit/r03_rechecks.csv',checks)
    bad=[z for z in checks if z['result']!='PASS'];print(len(checks),'independent checks',len(bad),'failures',bad)
    assert not bad
if __name__=='__main__':run()
