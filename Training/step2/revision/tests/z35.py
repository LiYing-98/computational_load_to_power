"""Independent offline recomputation first, comparisons with the old and review tables last."""
import argparse
import csv
import math
import runpy
import statistics as st
from pathlib import Path
import pandas as pd
import numpy as np

S=Path(__file__).resolve().parents[1]
R=S.parent
K=S/'Training_step2_revision_kit'
records=[]
REPS=['whole','position','dips']
def rd(name,root=R):
    return pd.read_csv(root/(name+'.csv'),keep_default_na=False)
def result(name):
    return rd(name,OUT/'results/z35')
def check(code,metric,ref,scope,unit,a,b,tol=0.,file='runs',weight='逐键比较',note='通过',level='独立明细复算'):
    delta=float(b)-float(a)
    if not abs(delta)<=tol:
        raise AssertionError((metric,scope,a,b,delta,tol))
    records.append([code,metric,ref,level,scope,weight,unit,a,b,delta,tol,
                    '键与计数精确' if tol==0 else '原文小数位半单位加浮点余量' if tol>.0001 else '协议数值误差限，参考表另受输出精度约束',
                    note,'results/z35/'+file+'.csv'])
def z3(*a,**kw):check('Z03',*a,**kw)
def z5(*a,**kw):check('Z05',*a,**kw)
def independent():
    # Reconstruct by pooling bin energies rather than the primary list of absolute power residuals.
    result_rows=result('runs')
    assert not result_rows.duplicated(['run_id','scale_s']).any()
    for source,folder in [('S01','nlr'),('X04','extension')]:
        b=rd(folder+'/bins').query('origin_s == 0 and common == True').copy()
        runkeys=['run_id','scale_s']
        keys=runkeys+['representation']
        if source=='X04':
            b=b.melt(id_vars=runkeys+['start_s','actual_W','valid_s','energy_kWh'],value_vars=[x+'_W' for x in REPS],
                     var_name='representation',value_name='reconstructed_W')
            b['representation']=b.representation.str[:-2]
            b['error_J']=(b.reconstructed_W*b.valid_s-3600000*b.energy_kWh).abs()
        else:
            b['error_J']=(b.reconstructed_kWh-b.actual_kWh).abs()*3600000
            b['start_s']=b.bin_start_s
        assert not b.duplicated(keys+['start_s']).any()
        joined=b.groupby(keys).agg(sec=('valid_s','sum'),boxes=('start_s','size'),q=('error_J','sum'),
                                   measured=('actual_W','max'),estimated=('reconstructed_W','max')).reset_index()
        main=result_rows[(result_rows.source==source)&(result_rows.bins>0)]
        valid=main[runkeys+['bins','valid_s']].merge(joined,on=runkeys,validate='one_to_many')
        assert len(valid)==len(joined)==len(main)*3 and (valid.bins==valid.boxes).all()
        prefix=folder+'/bins.csv'
        z3(source+' 有效秒最大绝对差',prefix,'全部有箱记录三表示','s',0,(valid.sec-valid.valid_s).abs().max(),1e-6)
        for name in REPS:
            j=main.merge(joined[joined.representation==name],on=runkeys,validate='one_to_one')
            z3(source+' '+name+' 能量反算MAE最大绝对差',prefix,'全量'+str(len(j))+'个运行尺度','W',0,(j[name+'_W'].astype(float)-j.q/j.sec).abs().max(),1e-5)
            z3(source+' '+name+' 峰值偏差最大绝对差',prefix,'全量有箱记录','W',0,(j[name+'_peak_bias_W'].astype(float)-(j.estimated-j.measured)).abs().max(),1e-5)
        orig=rd(folder+'/simplification').query("origin_s == 0 and rule_id == 'matched'")
        assert len(joined)==len(orig)
        for col in ['weighted_mae_W','max_abs_error_W','peak_bias_W','sum_abs_error_kWh','retained_share','tail_s','tail_kWh','valid_s','bins_kept']:
            tail=col in ['tail_s','tail_kWh','valid_s','bins_kept','retained_share']
            suffix={'weighted_mae_W':'_W','max_abs_error_W':'_worst_W','peak_bias_W':'_peak_bias_W','sum_abs_error_kWh':'_abs_kWh'}
            colname={'bins_kept':'bins','retained_share':'retained_valid'}.get(col,col)
            dif=[]
            for name in REPS:
                x=orig[orig.representation==name].set_index(runkeys)[col].sort_index()
                y=main.set_index(runkeys)[colname if tail else name+suffix[col]].sort_index().astype(float)
                assert x.index.equals(y.index)
                dif.append((x-y).abs().max())
            unit=col.split('_')[-1] if col not in ['bins_kept','retained_share'] else '箱' if col=='bins_kept' else '比例'
            z3(source+' '+col+' 原表最大绝对差',folder+'/simplification.csv','origin 0 matched 三法全部 '+str(len(orig))+' 行',unit,
               0,max(dif),{'W':1e-5,'s':1e-6,'kWh':1e-7,'比例':1e-9,'箱':0}[unit],level='原表对照')
    a=rd('nlr/filters').sort_values(['config_id','required','gap_factor']).reset_index(drop=True)
    y=result('filters').sort_values(['config_id','required','gap_factor']).reset_index(drop=True)
    assert a[['config_id','required','gap_factor']].equals(y[['config_id','required','gap_factor']])
    z3('全窗筛选计数不一致组','nlr/filters.csv','两缺口×两覆盖×9配置','组',0,((a.kept!=y.kept)|(a.total!=y.total)).sum(),file='filters',level='原表对照')
    for fac in [2,3]:
        for thr in [.95,.99]:
            idx=y[(y.gap_factor==fac)&(y.required==thr)]
            z3('全窗保留','nlr/filters.csv',f'缺口 {fac} 倍，覆盖 {thr}','次',a[(a.gap_factor==fac)&(a.required==thr)].kept.sum(),idx.kept.sum(),file='filters')
            assert idx[idx.lost>0].cards.eq(64).all()
    d=rd('survey/x04_runs')
    q=rd('extension/quality')
    zz=d.merge(q,on='run_id',validate='one_to_one')
    assert len(zz)==len(d)==len(q) and (zz.quality_status==zz.quality).all()
    z5('运行及质量层双向连接','survey/x04_runs.csv + extension/quality.csv','全部导出','份',len(d),len(zz),file='settings')
    # Independent self-join then compare each candidate directly with the baseline and the new table.
    d['save']=pd.to_numeric(d.checkpoint_interval,errors='coerce')
    pairkeys=['gpu_type','model','source_family','microbatch_size','sequence_length','grad_accum_steps','parallelism','save']
    p=d.merge(d,on=pairkeys,suffixes=('0','1'))
    p=p[p.method0<p.method1].copy()
    p['delta_W']=p.mean_W1-p.mean_W0
    p.index=pd.MultiIndex.from_frame(p[['run_id0','run_id1']].rename(columns={'run_id0':'left','run_id1':'right'}))
    for folder,j in [('extension/method_pairs.csv',rd('extension/method_pairs')),('survey/x04_runs.csv',result('pairs'))]:
        j=j.set_index(['left','right'])
        assert j.index.is_unique and p.index.is_unique and p.index.sort_values().equals(j.index.sort_values())
        assert (j.both_main==((p.quality_status0=='PASS_MAIN')&(p.quality_status1=='PASS_MAIN')).reindex(j.index)).all()
        z5('两端键与差值最大绝对差',folder,str(len(p))+' 候选对','W',0,(j.delta_W-p.delta_W).abs().max(),1e-5,'pairs')
    d=d[d.quality_status=='PASS_MAIN'].copy()
    d['microbatch_size+grad_accum_steps']=d.microbatch_size.astype(str)+'|'+d.grad_accum_steps.astype(str)
    raw=rd('results/input_checks').query("scope=='main'")
    out=result('support')
    for v in out.itertuples():
        fields=v.base.split('+')
        f=d if v.scope=='main' else d[(d.gpu_type=='H200')&(d.save.notna() if v.scope=='save_locked' else True)]
        f=f.dropna(subset=[v.extra])
        f=f[f.groupby(fields+[v.extra]).run_id.transform('count')>=2]
        f=f[f.groupby(fields)[v.extra].transform('nunique')>=2]
        assert len(f)==v.common_rows
        lock=result('membership')
        assert set(lock[(lock.branch==v.branch)&(lock.reason=='保留')].run_id)==set(f.run_id)
        if v.scope=='main' and '+' not in v.extra:
            old=raw[(raw.base==v.base)&(raw.extra==v.extra)].iloc[0]
            z5('同支持行数','results/input_checks.csv',v.branch,'份',old.common_rows,len(f),file='support',level='原表对照')
        if not len(f):
            assert v.before_W==v.after_W==''
            continue
        for names,label,col in [(fields,'before_W','mean_abs_from_group_median_before_W'),(fields+[v.extra],'after_W','mean_abs_from_group_median_after_W')]:
            value=(f.mean_W-f.groupby(names).mean_W.transform('median')).abs().mean()
            z5('同支持 '+label,'survey/x04_runs.csv',v.branch,'W',value,getattr(v,label),1e-5,'support','逐导出等权')
            if v.scope=='main' and '+' not in v.extra:
                z5('原偏离 '+label,'results/input_checks.csv',v.branch,'W',old[col],getattr(v,label),1e-5,'support','逐导出等权',level='原表对照')
    eq=result('equivalence')
    assert eq.same_members.all() and eq.same_partition.all()
    for scope in ['micro_locked','save_locked']:
        f=d[d.gpu_type=='H200']
        if scope=='save_locked':f=f[f.save.notna()]
        lists=[]
        for key in ['microbatch_size','grad_accum_steps','microbatch_size+grad_accum_steps']+(['save'] if scope=='save_locked' else []):
            labels=f.groupby(['method',key]).ngroup().to_numpy()
            lists.append(labels[:,None]==labels)
        z5('同组关系矩阵逐格不一致数','survey/x04_runs.csv',scope,'格',0,sum(np.count_nonzero(m!=lists[0]) for m in lists),file='equivalence')


def boundaries():
    # Use production functions here only as the units under test.
    z=runpy.run_path(str(S/'src/z35.py'))
    assert [z['verdict'](d) for d in (-.000011,-.00001,0,.00001,.000011)]==['改善','持平','持平','持平','变差']
    one=dict(a=0,b=900,s=870,actual=100,energy=87000/3600000,whole=100,dips=110,position=100,common=True,kept=True,tail=False)
    tail=dict(one,a=900,b=910,s=10,actual=8888,common=False,kept=False,tail=True,energy=88880/3600000)
    rr=z['summarize']([one,tail],900,880,910)
    assert rr['dips_W']==10 and rr['status']=='变差' and rr['bins']==1 and rr['tail_valid_s']==10
    assert z['summarize']([tail],900,10,10)['status']=='无箱'
    mins=[dict(one,a=i*60,b=(i+1)*60,s=58) for i in range(15)]
    z['common_check']('demo',{60:mins,900:[one]},900,870)
    def must_fail(fn,*args):
        try:fn(*args)
        except ValueError:return
        raise AssertionError('corrupt input accepted')
    mins[2]['common']=False
    must_fail(z['common_check'],'demo',{60:mins,900:[one]},900,870)
    must_fail(z['unique'],[{'run_id':'A'},{'run_id':'A'}])
    assert z['comparison']('Not reported','Not reported')=='both_unknown' and z['comparison']('4','')=='one_unknown'
    assert z['comparison']('4','20')=='different' and z['savenum']('4.0')=='4'
    a=[dict(gpu='A',model=str(i),save=str(i//2),micro=str(i//2+8),false_alias=str(i%2),mean_W=i,run_id=str(i)) for i in range(4)]
    def split(field):return z['partition'](a,('gpu',),(field,))[2]
    assert z['same_groups'](split('save'),split('micro')) and not z['same_groups'](split('save'),split('false_alias'))
    assert not z['partition'](a,('gpu','model'),('save',))[2] and not z['partition'](a[:3],('gpu',),('save',))[2]
    z3('边界断言异常','tests/z35.py','容差两端、单箱、尾箱、无箱、分钟断键、重复键','项',0,0,file='quarters',level='隔离测试')
    z5('边界断言异常','tests/z35.py','缺失、完全联动、等组数不同成员、固定模型无重复、单例','项',0,0,file='equivalence',level='隔离测试')

def review():
    folder=K/'reference/out'
    runs=result('runs')
    selected=runs[runs.quality!='PASS_LIMITED'].set_index(['run_id','scale_s'])
    ext=rd('06_bin_errors',folder).rename(columns={'run':'run_id','scale':'scale_s'}).set_index(['run_id','scale_s'])
    assert ext.index.is_unique and ext.index.sort_values().equals(selected.index.sort_values())
    for rep in REPS:
        for key,tail in [('','_W'),('_peak_bias','_peak_bias_W'),('_max_abs','_worst_W'),('_abs_kWh','_abs_kWh')]:
            diff=abs(ext[rep+key]-selected[rep+tail].astype(float))
            unit='kWh' if tail.endswith('kWh') else 'W'
            z3(rep+tail+' 最大绝对差','reference/out/06_bin_errors.csv','S01与X04主层全部运行尺度','kWh' if unit=='kWh' else 'W',
               0,diff.max(),1e-7 if unit=='kWh' else 1e-5,level='参考表比对',note='最大差记录 '+str(diff.idxmax()))
    assert (ext.bins==selected.bins.reindex(ext.index)).all()
    g=result('groups')
    for x in rd('07_compression_by_task',folder).itertuples():
        src='X04' if x.task=='X04' else 'S01'
        task=x.task if x.task in ('SD','LoRA') else 'ALL'
        sub=g[(g.task==task)&(g.source==src)&(g.quality!='PASS_LIMITED')&(g.cards=='ALL')&(g.family=='ALL')&
              (g.scale_s==x.scale)&(g.qtr_group==('3+' if x.min_bins==3 else 'ALL'))]
        assert len(sub)==1
        r=sub.iloc[0]
        for ff,gg in [('jobs','runs'),('bins','bins'),('better','improved'),('same','ties'),('worse','worse'),
                      ('max_bin_error_dips','dips_worst_W')]+[(rep,rep+'_W') for rep in REPS]:
            watt=gg.endswith('_W')
            z3('07 '+ff,'reference/out/07_compression_by_task.csv',f'{x.task} {x.scale}s ≥{x.min_bins}箱','W' if watt else '箱' if gg=='bins' else '次',
               getattr(x,ff),r[gg],1e-5 if watt else 0,'groups','运行等权',level='参考表比对')
    for x in rd('mae_by_support',folder).itertuples():
        sub=runs[(runs.source=='S01')&(runs.scale_s==x.scale_s)&(runs.bins>=x.min_bins)]
        if x.task!='combined':sub=sub[sub.task==x.task]
        assert (sub.dips_W.astype(float)>sub.position_W.astype(float)).sum()==x.dips_worse_than_position
        assert (sub.dips_W.astype(float)>sub.whole_W.astype(float)).sum()==x.dips_worse_than_whole
        z3('原支持记录数','reference/out/mae_by_support.csv',f'{x.task} {x.scale_s}s ≥{x.min_bins}箱','次',
           x.jobs,len(sub),file='groups',level='参考表比对',note='该表按当前尺度计箱且严格比大小。专项分钟沿用刻钟组，判断另设持平带。')
    ps=result('pair_summary')
    pairs=result('pairs')
    for x in rd('04_x04_paired',folder).itertuples():
        f={'known_save':'same','unknown_save':'unknown','main':'all'}[x.criterion]
        row=ps[(ps.method0==x.left)&(ps.method1==x.right)&(ps.save_check==f)].iloc[0]
        use=pairs[(pairs.method0==x.left)&(pairs.method1==x.right)&pairs.both_main]
        if f!='all':use=use[(use.save_check=='same')==(f=='same')]
        assert '|'.join(sorted(use.gpu_type.unique()))==x.gpu
        for a,b in [('n','pairs'),('negative','negative'),('median_W','median_W'),('min_W','min_W'),('max_W','max_W')]:
            watt=a.endswith('_W')
            z5('04 '+a,'reference/out/04_x04_paired.csv',x.right+'−'+x.left+' '+f,'W' if watt else '对',
               getattr(x,a),row[b],1e-5 if watt else 0,'pair_summary','逐对等权',level='参考表比对')
    base=result('settings')
    for x in rd('05_x04_linkage',folder).itertuples():
        part=base[(base.quality_status=='PASS_MAIN')&(base.gpu_type=='H200')&(base.microbatch_size==x.microbatch_size)&
                  (base.grad_accum_steps==x.grad_accum_steps)&(base.save.astype(str)==str(x.save))]
        assert len(part)==x.rows and part.model.nunique()==x.models
        z5('05 组合均值','reference/out/05_x04_linkage.csv',f'H200 {x.microbatch_size}×{x.grad_accum_steps} 保存{x.save}，{x.rows}份','W',
           x.mean_W,part.mean_W.mean(),1e-5,'settings','导出等权',level='参考表比对')
    original='reports/final_research_report.md'
    text=(R/original).read_text(encoding='utf8')
    for source,sc,rep,old in [('S01',60,'position',144.74),('S01',60,'dips',52.64),('S01',900,'dips',12.85),
                              ('X04',900,'position',1.91),('X04',900,'dips',1.96)]:
        r=g[(g.source==source)&(g.quality!='PASS_LIMITED')&(g.cards=='ALL')&(g.task=='ALL')&(g.family=='ALL')&(g.qtr_group=='ALL')&(g.scale_s==sc)].iloc[0]
        assert f'{old:.2f}' in text
        z3('原报告 '+rep,original,f'{source} {sc}s','W',old,r[rep+'_W'],.0050001,'groups','运行等权中位',level='原文对照')
    for key,old0,old1 in [('save',69.82,47.42),('microbatch_size',102.36,84.36)]:
        r=result('support').set_index('branch').loc['main/gpu_type+method/'+key]
        for col,old in [('before_W',old0),('after_W',old1)]:
            assert f'{old:.2f}' in text
            z5('原报告 '+col,original,key,'W',old,r[col],.0050001,'support','导出等权',level='原文对照')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',default='.')
    OUT=Path(p.parse_args().out)
    independent()
    boundaries()
    review()
    header=(K/'templates/audit/rechecks.csv').read_text(encoding='utf-8-sig').splitlines()[0]
    (OUT/'audit').mkdir(parents=True,exist_ok=True)
    with (OUT/'audit/check_z35.csv').open('w',encoding='utf-8-sig',newline='') as f:
        f.write(header+'\n')
        csv.writer(f,lineterminator='\n').writerows(records)
    print('Z03/Z05 independent and boundary checks passed:',len(records))

