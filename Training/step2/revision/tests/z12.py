"""Independent cross-check. Recompute from original dip records first, then compare review tables."""
import argparse
import csv
import itertools
import json
import math
import runpy
import statistics as stat
from collections import defaultdict
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
OLD=BASE.parent
KIT=BASE/'Training_step2_revision_kit'
REFER=KIT/'reference/out'
TOL={'s':1e-6,'W':1e-5,'kWh':1e-7,'ratio':1e-9,'count':0}
HEAD='check_id,metric,source_ref,evidence_level,sample_scope,weighting,unit,reference_value,recomputed_value,delta,tolerance,tolerance_basis,explanation,evidence_path'.split(',')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(base,name):
    with (base/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def unique(rows,*keys):
    d={}
    for r in rows:
        key=tuple(r[k] for k in keys)
        key=key[0] if len(keys)==1 else key
        need(key not in d,'duplicate key '+str(key))
        d[key]=r
    return d


class Audit:
    def __init__(self,out):
        self.root=Path(out).resolve()
        need(self.root.is_relative_to(BASE),'keep checks in revision')
        self.data=self.root/'results/z12'
        self.lines=[]
        self.tests=defaultdict(list)

    def one(self,code,metric,ref,level,sample,weight,unit,a,b,text,name,tol=None,basis=None):
        t=TOL[unit] if tol is None else tol
        reason=basis or ('计数相等' if t==0 else '协议绝对容差，考虑积分和源表精度')
        diff=float(b)-float(a)
        need(abs(diff)<=t, f'{metric} {sample} {a} -> {b} tolerance {t}')
        self.lines.append([code,metric,ref,level,sample,weight,unit,a,b,diff,t,reason,text,'results/z12/'+name+'.csv'])

    def test(self,code,metric,source,unit,name,a,b):
        self.tests[code,metric,source,unit,name].append(abs(float(a)-float(b)))

    def finish(self):
        for (code,metric,source,unit,name),errors in self.tests.items():
            if source.startswith('reference/'):
                source='Training_step2_revision_kit/'+source
            level='独立审查表核对' if 'reference/out/' in source else '派生明细异法交叉核对'
            self.one(code,metric,source,level,str(len(errors))+'项','最大绝对差',
                    unit,0,max(errors),'原始遥测未重新积分，按不同来源表或不同算法比对。',name)
        dest=self.root/'audit/check_z12.csv'
        dest.parent.mkdir(exist_ok=True)
        with dest.open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(HEAD)
            w.writerows(self.lines)
        print('PASS Z01 Z02 Z08',len(self.lines),'audit metrics,',sum(map(len,self.tests.values())),'individual comparisons')


def isolated(audit):
    z=runpy.run_path(str(BASE/'src/z12.py'))
    P=z['Piece']
    at=z['ticks']
    clip=lambda x,y:P('example',at(x),at(y),1e-5,True,True,0)
    span=at(500)
    edges=z['slices'](span,'absolute')
    tests=[]
    def check(label,test):
        need(test,label)
        tests.append(label)
    check('short',z['slices'](at(359.999999),'absolute') is None)
    check('exact',z['slices'](at(360),'absolute')[1:3]==(at(300),at(300)))
    u=z['position']([clip(240,490)],edges,[(0,span)])
    check('both cuts',[u[k+'_s'] for k in ('head','middle','tail')]==[60,140,50])
    u=z['position']([],edges,[(0,span)])
    check('zero dip',u['deep_s']==0 and u['head_share'] is None)
    check('equality',z['cut'](at(300),at(440),edges)==(0,at(140),0))
    p=clip(1,2)
    def candidate(end,limit,gaps):
        q=P('second',at(end),at(3),.002,True,False,2)
        return z['clusters']([p,q],gaps,limit)
    for threshold in (210000,500000):
        test_gap={(2000000,2000000+threshold)}
        close=candidate(2+threshold/1e6,threshold,test_gap)
        check('equal gap',len(close)==1 and len(close[0])==2)
        check('too large',len(candidate(2+threshold/1e6,threshold-1,test_gap))==2)
        check('valid inside',len(candidate(2+threshold/1e6,threshold,
              {(2000000,2000001),(2000002,2000000+threshold)}))==2)
        check('wrong mask edge',len(candidate(2+threshold/1e6,threshold,{(1999999,2000000+threshold)}))==2)
        info=z['timing'](close)
        check('censored',info['longest_censored'] and info['start_gap_s'] is None and
              abs(info['longest_s']-(2-threshold/1e6))<1e-10)
    check('one middle',z['timing']([[clip(290,320)]],(at(300),at(440)))['crossing']==1)
    check('empty intervals',z['timing']([])['end_to_start_s'] is None)
    audit.one('Z02','隔离边界测试','tests/z12.py#isolated','构造例','人工输入，不进研究','逐例','count',17,len(tests),
              '检验短窗、跨两界、零谷、重复端点、整缺口阈值、含有效值、截断和中段无配对。','conservation')


def independent(a):
    jobs=unique((r for r in read(OLD,'nlr/jobs') if r['window_kind']=='full'),'run_id')
    loc=unique(read(a.data,'locations'),'run_id','rule','split')
    timing=unique(read(a.data,'event_jobs'),'run_id','rule','join','split')
    masks=defaultdict(dict)
    for r in read(OLD,'nlr/mask'):
        if r['valid']=='False':
            masks[r['mask_id']][round(float(r['start_s'])*1e6)]=round(float(r['end_s'])*1e6)
    dips=defaultdict(list)
    for r in read(OLD,'nlr/dips'):
        dips[r['run_id'],r['rule_id']].append(r)
    link=unique(read(a.data,'event_map'),'segment_id','join')
    events=unique(read(a.data,'events'),'event_id')
    source='Training/step2/nlr/dips.csv'
    lora=[]
    def test(metric,unit,old,new,name='event_jobs'):
        a.test('Z01' if name=='locations' else 'Z02',metric,source,unit,name,old,new)
    for run,job in jobs.items():
        t=float(job['span_s'])
        gaps=masks[job['mask_id']]
        for rule in ('relative','fixed'):
            seq=sorted(dips[run,rule],key=lambda r:float(r['start_s']))
            total=math.fsum(float(r['duration_s']) for r in seq)
            def elapsed(limit):
                return math.fsum(min(float(r['duration_s']),max(0,limit-float(r['start_s']))) for r in seq)
            if rule=='relative' and job['task']=='LoRA':
                lora.append((elapsed(300),elapsed(900),total))
            for split,i,j in [('absolute',300,t-60),('fraction',.1*t,.9*t)]:
                record=loc[run,rule,split]
                for k,v in zip(('head_s','middle_s','tail_s'),(elapsed(i),elapsed(j)-elapsed(i),total-elapsed(j))):
                    test('累计函数切分 '+k,'s',v,record[k],'locations')
                test('累计低谷秒','s',total,record['deep_s'],'locations')
                if total:
                    test('首段占比','ratio',elapsed(i)/total,record['head_share'],'locations')
            # Construct a graph on source dip ids from entire invalid mask blocks.
            left={round(float(r['end_s'])*1e6):i for i,r in enumerate(seq)}
            right={round(float(r['start_s'])*1e6):i for i,r in enumerate(seq)}
            for method,limit in [('strict',0),('gap021',210000),('gap050',500000)]:
                cut=set(range(len(seq)+1))
                for start,end in gaps.items():
                    if end-start<=limit and start in left and end in right:
                        need(left[start]+1==right[end],'invalid graph edge')
                        cut.remove(right[end])
                split_at=sorted(cut)
                parts=[]
                for x,y in zip(split_at,split_at[1:]):
                    first,last=seq[x],seq[y-1]
                    key=link[first['dip_id'],method]['event_id']
                    record=events.pop(key)
                    for r in seq[x:y]:
                        item=link.pop((r['dip_id'],method))
                        need(item['event_id']==key and item['mask_id']==job['mask_id'],'bad assignment')
                    test('事件起点','s',first['start_s'],record['start_s'],'events')
                    test('事件终点','s',last['end_s'],record['end_s'],'events')
                    length=math.fsum(float(r['duration_s']) for r in seq[x:y])
                    test('事件有效秒','s',length,record['valid_s'],'events')
                    test('事件电量','kWh',math.fsum(float(r['energy_kWh']) for r in seq[x:y]),record['energy_kWh'],'events')
                    pieces=[(float(r['start_s']),float(r['end_s'])) for r in seq[x:y]]
                    parts.append((length,pieces))
                for split,i,j in [('absolute',300,t-60),('fraction',.1*t,.9*t)]:
                    r=timing[run,rule,method,split]
                    test('事件数','count',len(parts),r['events'])
                    test('最长有效秒','s',max(x for x,_ in parts),r['longest_s'])
                    middle=[p for _,p in parts if any(s<j and e>i for s,e in p)]
                    test('中段事件数','count',len(middle),r['middle_events'])
                    if len(middle)<2:
                        need(not r['middle_start_gap_s'] and not r['middle_end_to_start_s'],'missing pair reported')
                    else:
                        test('中段起点间距','s',stat.median(q[0][0]-p[0][0] for p,q in zip(middle,middle[1:])),r['middle_start_gap_s'])
                        test('中段相邻间隔','s',stat.median(q[0][0]-p[-1][1] for p,q in zip(middle,middle[1:])),r['middle_end_to_start_s'])
    need(not events and not link and len(loc)==184 and len(timing)==552,'support mismatch')
    del events,link
    return loc,timing,lora


def decompose(a):
    revised=unique(read(a.data,'closure'),'task','rule','bands','weighting','left_n','right_n')
    ck=unique((r for r in read(OLD,'results/closure') if r['window_kind']=='full'),'left','right','rule_id','weighting')
    detail=unique((r for r in read(OLD,'results/decomposition') if r['window_kind']=='full'),'left','right','rule_id','weighting','state')
    states=defaultdict(list)
    for r in read(OLD,'nlr/states'):
        if r['window_kind']=='full':
            states[r['task'],r['n'],r['rule_id']].append(r)
    def recompute(task,n,rule,bands,wt):
        result=defaultdict(lambda:[0.,0.])
        jobs={}
        for r in states[task,n,rule]:
            weight=1 if wt=='job' else float(r['window_s'])
            jobs[r['run_id']]=weight
            label='other' if bands=='2' and r['label']!='deep' else r['label']
            result[label][0]+=weight*float(r['time_share'])
            result[label][1]+=weight*float(r['mean_contribution_W'])
        return {label:(x/sum(jobs.values()),y/sum(jobs.values())) for label,(x,y) in result.items()}
    for (task,rule,bands,wt,n,m),entry in revised.items():
        raw=(task+'-'+n.zfill(2),task+'-'+m.zfill(2),rule+('_binary' if bands=='2' else ''),wt)
        left=recompute(task,n,rule,bands,wt)
        right=recompute(task,m,rule,bands,wt)
        net=cross=extra=0.
        for label,(x,u) in left.items():
            y,v=right[label]
            if x*y:
                net+=v-u
                cross+=x*v/y-y*u/x
            else:
                extra+=v-u
        values={'delta_W':net+extra,'sum_power_effect_W':(net+cross)/2,'sum_time_effect_W':(net-cross)/2,'sum_undivided_W':extra}
        for key,value in values.items():
            a.test('Z08','异法重算 '+key,'Training/step2/nlr/states.csv','W','closure',value,entry[key])
            a.test('Z08','基线 '+key,'Training/step2/results/closure.csv','W','closure',ck[raw][key],entry[key])
    for r in read(a.data,'decomposition'):
        raw=(r['task']+'-'+r['left_n'].zfill(2),r['task']+'-'+r['right_n'].zfill(2),
             r['rule']+('_binary' if r['bands']=='2' else ''),r['weighting'],r['state'])
        for col in ('power_effect_W','time_effect_W','net_W','undivided_W'):
            a.test('Z08','状态分项 '+col,'Training/step2/results/decomposition.csv','W','decomposition',detail[raw][col],r[col])
    need(len(revised)==128,'effect coverage')
    return revised


def review(a,loc,timing,lora,revised):
    # Only after the recomputation above, load audit materials, never to derive production results.
    longest=unique((r for r in read(a.data,'events') if r['is_longest']=='True'),'run_id','rule','join')
    group=unique(read(a.data,'position_groups'),'task','gpu_count','rule','split')
    eventgroups=unique(read(a.data,'event_groups'),'task','gpu_count','rule','split','join')
    for r in read(OLD,'nlr/dip_jobs'):
        k=(r['run_id'],r['rule_id'])
        x=loc[k+('fraction',)]
        v=timing[k+('strict','fraction')]
        for left,right in [('early_s','head_s'),('middle_s','middle_s'),('late_s','tail_s'),('cumulative_s','deep_s')]:
            a.test('Z01','原相对位置 '+left,'Training/step2/nlr/dip_jobs.csv','s','locations',r[left],x[right])
        a.test('Z02','原最长片段','Training/step2/nlr/dip_jobs.csv','s','event_jobs',r['max_s'],v['longest_s'])
    def compare(code,filename,column,sample,unit,old,new,name,weight='逐作业',message='明细核对，非独立日志测量。'):
        tol=TOL[unit]
        why='协议绝对容差' if tol else '精确计数'
        if filename.startswith(('01_','02_','03_','08_','09_')) and unit!='count' and float(old)!=0:
            tol=max(tol, .5001*10**(math.floor(math.log10(abs(float(old))))-9))
            why='取协议容差与审查表10位有效数字末位半单位含浮点余量的较大者'
        a.one(code,column,'Training_step2_revision_kit/reference/out/'+filename,'独立审查表核对',sample,weight,unit,old,new,message,name,tol,why)
    for r in read(REFER,'lora_per_run'):
        run,rule=r['run_id'],r['rule']
        x=loc[run,rule,'absolute']
        item=timing[run,rule,'strict','absolute']
        sample=run+' '+rule
        for old,new in [('first300_s','head_s'),('last60_s','tail_s'),('interior_s','middle_s'),('first300_share','head_share'),('deep_s','deep_s')]:
            a.test('Z01',old,'reference/out/lora_per_run.csv','s' if old.endswith('_s') else 'ratio','locations',r[old],x[new])
        for old,new in [('pieces','events'),('censored','censored'),('maximum_piece_s','longest_s')]:
            a.test('Z02',old,'reference/out/lora_per_run.csv','s' if old.endswith('_s') else 'count','event_jobs',r[old],item[new])
        a.test('Z02','原片段最长截断','reference/out/lora_per_run.csv','count','event_jobs',r['maximum_censored']=='True',item['longest_censored']=='True')
        for code,j in [('210','gap021'),('500','gap050')]:
            e=longest[run,rule,j]
            for suffix,field in [('_s','valid_s'),('_start_s','start_s')]:
                col='max_linked_'+code+'ms'+suffix
                a.test('Z02',col,'reference/out/lora_per_run.csv','s','events',r[col],e[field])
    for r in read(REFER,'lora_by_node_count'):
        key=('LoRA',str(int(r['n'])*4),r['rule'],'absolute')
        sample=' '.join(key)
        for col,field in [('deep_s','deep_s'),('first300_s','head_s'),('last60_s','tail_s'),('interior_s','middle_s'),('first300_share','head_share')]:
            compare('Z01','lora_by_node_count.csv',col,sample,'ratio' if 'share' in col else 's',r[col],group[key][field],'position_groups','作业等权')
        for col,cut in [('maximum_piece_s','strict'),('max_linked_210ms_s','gap021'),('max_linked_500ms_s','gap050')]:
            compare('Z02','lora_by_node_count.csv',col,sample,'s',r[col],eventgroups[key+(cut,)]['longest_s'],'event_groups','作业等权')
    controls=json.loads((REFER/'checks.json').read_text(encoding='utf-8-sig'))
    v=group['LoRA','all','relative','absolute']
    compare('Z01','checks.json','LoRA_deep_first_300_fraction','LoRA 21 relative','ratio',controls['LoRA_deep_first_300_fraction'],
        v['head_pooled_share'],'position_groups','汇总秒数比','与逐作业先算占比再平均的分母不同。')
    for field,v2 in [('LoRA_deep_first_300_each_fraction_min',min(x/z for x,y,z in lora)),
            ('LoRA_deep_first_900_each_fraction_min',min(y/z for x,y,z in lora)),
            ('LoRA_deep_first_900_fraction',sum(y for x,y,z in lora)/sum(z for x,y,z in lora))]:
        compare('Z01','checks.json',field,'LoRA 21 relative','ratio',controls[field],v2,'events',
            '作业内占比的最小值' if field.endswith('min') else '汇总秒数比','用相同低谷片段裁至第300或900秒。')
    for metric,value in [('longest_censored',eventgroups['LoRA','all','relative','absolute','strict']['longest_censored_total']),
            ('begin_zero_050',sum(x['task']=='LoRA' and x['rule']=='relative' and x['join']=='gap050' and float(x['start_s'])==0 for x in longest.values()))]:
        compare('Z02','checks.json',metric,'LoRA 21 relative','count',controls[metric],value,'events','按作业计数')
    for r in read(REFER,'01_jobs'):
        k=r['run'],r['rule']
        for j,col in [('strict','longest_s'),('gap021','joined21_low_s'),('gap050','joined50_low_s')]:
            a.test('Z02','全样本 '+col,'reference/out/01_jobs.csv','s','events',r[col],longest[k+(j,)]['valid_s'])
    for r in read(REFER,'02_groups'):
        k=r['task'],r['gpu'],r['rule'],'absolute'
        for col,field in [('deep_s','deep_s'),('first300_share','head_share'),('f','deep_over_valid')]:
            compare('Z01','02_groups.csv',col,' '.join(k),'s' if col=='deep_s' else 'ratio',r[col],group[k][field],'position_groups','作业等权')
    for r in read(REFER,'03_decomposition'):
        k=r['task'],r['rule'],'2','job',r['node0'],r['node1']
        for old,new in [('level_W','sum_power_effect_W'),('share_W','sum_time_effect_W'),('delta_W','delta_W')]:
            compare('Z08','03_decomposition.csv',old,' '.join(k),'W',r[old],revised[k][new],'closure','作业等权','两档；时间占比及水平由各组平均占时和平均功率贡献恢复。')
    cpu=unique(read(a.data,'cpu_observations'),'run_id','host_id')
    high=max(cpu.values(),key=lambda x:float(x['C_W']))['host_id']
    for r in read(REFER,'08_host'):
        k=r['run_id'],r['host_id']
        need(r['host_id']==high,'unexpected high host')
        for old,new in [('proxy_W_vs_median','C_vs_median_W'),('G4_W_vs_median','G4_vs_median_W')]:
            compare('Z08','08_host.csv',old,r['run_id'],'W',r[old],cpu[k][new],'cpu_observations','同作业内主机中位数偏差')
    groups=unique(read(a.data,'cpu_groups'),'task','gpu_count')
    leave=unique(read(a.data,'cpu_leave_one'),'task','gpu_count','host_id')
    for r in read(REFER,'09_host_reuse'):
        task,n=r['config'].split('-')
        k=task,str(int(n)*4)
        x=groups[k]
        for old,new in [('jobs','jobs'),('job_hosts','observations'),('unique','hosts'),('common','common'),
                        ('med_range','range_median_W'),('proxy_median_W','job_median_W')]:
            compare('Z08','09_host_reuse.csv',old,r['config'],'W' if new.endswith('_W') else 'count',r[old],x[new],'cpu_groups','配置内主机与作业')
        sens=leave[k+(high,)]['sensitivity_median_W'] if k+(high,) in leave else x['range_median_W']
        compare('Z08','09_host_reuse.csv','med_range_sensitivity',r['config'],'W',r['med_range_sensitivity'],sens,
                'cpu_leave_one','敏感性对照','主分析保留所有主机，最高值代号未出现的配置沿用原值。')
    rounded=[('Z01','首段秒',256.53,v['head_s'],'s','position_groups'),('Z01','中段秒',2.30,v['middle_s'],'s','position_groups'),
             ('Z01','末段秒',17.24,v['tail_s'],'s','position_groups'),('Z01','首段占比',92.99,100*float(v['head_share']),'%','position_groups'),
             ('Z01','固定线首段占比',92.67,100*float(group['LoRA','all','fixed','absolute']['head_share']),'%','position_groups')]
    for key,metric,old,value,unit,table in rounded:
        auditref='Training_step2_revision_kit/Codex_Training_step2_专项修订任务书.md §三'
        a.one(key,metric,auditref,'正文舍入交叉核对','LoRA 21','作业等权',unit,old,value,'逐作业统计。',table,.00500001,'两位小数末位半单位加浮点余量')
    for mode,col,old in [('relative','delta_W',-221.56),('relative','sum_power_effect_W',-51.46),
                          ('relative','sum_time_effect_W',-170.10),('fixed','sum_power_effect_W',-51.79),('fixed','sum_time_effect_W',-169.77)]:
        value=revised['LoRA',mode,'2','job','2','16'][col]
        a.one('Z08',col,'Training/step2/reports/final_research_report.md Q3','原报告舍入值','LoRA 8→64 卡 '+mode,'作业等权',
              'W',old,value,'全窗两档，跨机每节点四卡均摊。','closure',.00500001,'两位小数末位半单位加浮点余量')


def run(out):
    a=Audit(out)
    isolated(a)
    loc,timing,lora=independent(a)
    revised=decompose(a)
    review(a,loc,timing,lora,revised)
    a.finish()


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--out',default='.')
    run(cli.parse_args().out)
