"""Z03 / Z05, offline, read only the local Step2 observation and configuration evidence."""
import argparse
import csv
import itertools as it
import math
import statistics as st
import tarfile
import json
from collections import Counter, defaultdict
from pathlib import Path

S = Path(__file__).resolve().parents[1]
R = S.parent
REPS = ('whole','position','dips')
EPS = 1e-5
C = 3_600_000
COUNT_MISSING = ('','no','Not reported','NA','N/A','Unknown','unknown')
SUFFIX = {'S01':'nlr','X04':'extension'}

def require(condition,msg):
    if not condition:
        raise ValueError(msg)

def source(name):
    with (R/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)

def save(name,arr):
    require(bool(arr),name+' empty')
    fields=list(dict.fromkeys(k for row in arr for k in row))
    with (OUT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
        wr.writeheader()
        wr.writerows(arr)

def unique(data,fields=('run_id',)):
    idx={}
    for r in data:
        key=tuple(r[k] for k in fields)
        if len(key)==1:key=key[0]
        require(key not in idx,'duplicate '+str(key))
        idx[key]=r
    return idx

def group(rows,key):
    res=defaultdict(list)
    for r in rows:res[key(r)].append(r)
    return res

def flag(x):
    require(x in ('True','False'),'invalid boolean '+x)
    return x=='True'

def verdict(d):
    return '改善' if d < -EPS else '变差' if d>EPS else '持平'

def bucket(n):
    return '3+' if n>=3 else str(n)

def z03_bins(source_id):
    """Put the three series in one row after validating native keys and support."""
    wide={}
    for r in source(SUFFIX[source_id]+'/bins'):
        if float(r['origin_s'])!=0:continue
        run=r['run_id'];scale=int(r['scale_s'])
        a=float(r.get('bin_start_s',r.get('start_s')))
        b=float(r.get('bin_end_s',r.get('end_s')))
        key=run,scale,a
        sec=float(r['valid_s']);tail=b-a<scale-1e-7
        keep=flag(r['kept']); common=flag(r['common'])
        require(scale in (60,900) and 0<sec<=b-a+1e-6 and b-a<=scale+1e-6 and a%scale==0,str(key)+' span')
        require(keep==(not tail and sec>=scale*.95-1e-7) and (not common or keep),str(key)+' support')
        actual=float(r['actual_W'])
        energy=float(r.get('actual_kWh',r.get('energy_kWh')))
        require(abs(actual*sec/C-energy)<=1e-7,str(key)+' energy')
        meta=dict(a=a,b=b,s=sec,kept=keep,common=common,tail=tail,actual=actual,energy=energy)
        row=wide.setdefault(key,meta.copy())
        require(all(row[k]==v for k,v in meta.items()),str(key)+' observed support differs')
        if source_id=='S01':
            require(flag(r['is_tail'])==tail and r['rule_id']=='observed' and r['mask_id']==run+'-3',str(key)+' rule')
            rep=r['representation']
            require(rep in REPS and rep not in row,str(key)+' representation duplicate')
            row[rep]=float(r['reconstructed_W'])
            require(abs(row[rep]*sec/C-float(r['reconstructed_kWh']))<=1e-7,str(key)+' representation energy')
        else:
            require('whole' not in row,str(key)+' duplicate')
            for name in REPS:row[name]=float(r[name+'_W'])
    runs=defaultdict(lambda:{60:[],900:[]})
    for (run,scale,a),r in sorted(wide.items()):
        require(all(rep in r and math.isfinite(r[rep]) for rep in REPS),run+' missing representation')
        runs[run][scale].append(r)
    return runs

def common_check(run,by_scale,span,valid):
    for scale,series in by_scale.items():
        require(series and series[0]['a']==0 and abs(series[-1]['b']-span)<1e-6,run+' boundary')
        require(all(x['b']==y['a'] for x,y in it.pairwise(series)),run+' interval discontinuity')
        require(abs(math.fsum(x['s'] for x in series)-valid)<1e-6,run+' seconds')
    detail=[]
    for q in by_scale[900]:
        mins=[m for m in by_scale[60] if q['a']<=m['a']<q['b']]
        accepted=q['kept'] and len(mins)==15 and all(m['kept'] for m in mins)
        require(q['common']==accepted and all(m['common']==accepted for m in mins),run+' common')
        err_s=math.fsum(m['s'] for m in mins)-q['s']
        errs={p+'_resid_kWh':(math.fsum(m['s']*m[p] for m in mins)-q['s']*q[p])/C for p in ('actual',*REPS)}
        require(abs(err_s)<1e-6 and max(map(abs,errs.values()))<1e-7,run+' nested bins')
        detail.append(dict(run_id=run,start_s=q['a'],end_s=q['b'],valid_s=q['s'],gap_s=max(0,q['b']-q['a']-q['s']),
                           common=accepted,tail=q['tail'],minute_n=len(mins),kept_minutes=sum(x['kept'] for x in mins),resid_s=err_s,**errs))
    return detail

def summarize(series,scale,run_valid,span):
    matched=[r for r in series if r['common']]
    tail=[r for r in series if r['tail']]
    other=[r for r in series if r['kept'] and not r['common']]
    sec=math.fsum(r['s'] for r in matched)
    out=dict(scale_s=scale,bins=len(matched),native_n=sum(x['kept'] for x in series),noncommon_n=len(other),
             noncommon_s=math.fsum(x['s'] for x in other),noncommon_kWh=math.fsum(x['energy'] for x in other),
             coverage_reject=sum(not x['kept'] and not x['tail'] for x in series),
             valid_s=sec,full_valid_s=run_valid,span_s=span,retained_valid=sec/run_valid,retained_span=sec/span,
             tail_n=len(tail),tail_s=math.fsum(x['b']-x['a'] for x in tail),tail_valid_s=math.fsum(x['s'] for x in tail),
             tail_kWh=math.fsum(x['energy'] for x in tail))
    if not matched:
        return out|dict(status='无箱')
    peak=max(matched,key=lambda r:r['actual'])
    out.update(actual_peak_W=peak['actual'],actual_peak_s=peak['a'])
    for p in REPS:
        joules=math.fsum(abs(r[p]-r['actual'])*r['s'] for r in matched)
        worst=max(matched,key=lambda r:abs(r[p]-r['actual']))
        max_r=max(matched,key=lambda r:r[p])
        out.update({p+'_W':joules/sec,p+'_abs_kWh':joules/C,p+'_peak_bias_W':max_r[p]-peak['actual'],p+'_peak_s':max_r['a'],
                    p+'_worst_W':abs(worst[p]-worst['actual']),p+'_worst_s':worst['a'],p+'_worst_actual_W':worst['actual'],
                    p+'_worst_est_W':worst[p]})
    d=out['dips_W']-out['position_W']
    return out|dict(delta_W=d,status=verdict(d))

def aggregate(runs):
    groups=defaultdict(list)
    for r in runs:
        is_nlr=r['source']=='S01'
        for task in ('ALL',r['task']):
            for cards in (['ALL',r['cards']] if is_nlr else ['ALL']):
                for family in (['ALL'] if is_nlr else ['ALL',r['family']]):
                    for qtr in ('ALL',r['qtr_group']):
                        key=r['source'],r['quality'],task,cards,family,qtr,r['scale_s']
                        groups[key].append(r)
    out=[]
    for keys,all_rows in groups.items():
        entry=dict(zip(('source','quality','task','cards','family','qtr_group','scale_s'),keys))
        rr=[r for r in all_rows if r['bins']]
        entry.update(total=len(all_rows),runs=len(rr),no_bins=len(all_rows)-len(rr),bins=sum(r['bins'] for r in rr),
                     qtr_n=sum(r['qtr_n'] for r in rr),valid_s=math.fsum(r['valid_s'] for r in rr),
                     tail_s=math.fsum(r['tail_s'] for r in all_rows),tail_valid_s=math.fsum(r['tail_valid_s'] for r in all_rows),
                     tail_kWh=math.fsum(r['tail_kWh'] for r in all_rows),native_n=sum(r['native_n'] for r in all_rows),
                     min_dt_s=min((r['median_dt_s'] for r in all_rows if r['median_dt_s']!=''),default=''),
                     median_dt_s=st.median(r['median_dt_s'] for r in all_rows) if keys[0]=='X04' else '',
                     max_dt_s=max((r['median_dt_s'] for r in all_rows if r['median_dt_s']!=''),default=''))
        if rr:
            for p in REPS:
                worst=max(rr,key=lambda r:r[p+'_worst_W'])
                vals=[r[p+'_W'] for r in rr]
                entry.update({p+'_W':st.median(vals),p+'_mean_W':st.mean(vals),p+'_seconds_W':math.fsum(r[p+'_W']*r['valid_s'] for r in rr)/entry['valid_s'],
                              p+'_peak_bias_W':st.median(r[p+'_peak_bias_W'] for r in rr),
                              p+'_abs_kWh':math.fsum(r[p+'_abs_kWh'] for r in rr),p+'_worst_W':worst[p+'_worst_W'],
                              p+'_worst_run':worst['run_id'],p+'_worst_s':worst[p+'_worst_s']})
            loss=max(rr,key=lambda r:r['delta_W'])
            entry.update(delta_W=st.median(r['delta_W'] for r in rr),median_difference_W=entry['dips_W']-entry['position_W'],
                         delta_mean_W=st.mean(r['delta_W'] for r in rr),improved=sum(r['status']=='改善' for r in rr),
                         ties=sum(r['status']=='持平' for r in rr),worse=sum(r['status']=='变差' for r in rr),
                         worst_change_run=loss['run_id'] if loss['status']=='变差' else '',worst_change_W=loss['delta_W'] if loss['status']=='变差' else '',
                         retained_valid=st.median(r['retained_valid'] for r in rr),retained_span=st.median(r['retained_span'] for r in rr))
        out.append(entry)
    return out

def z03(jobs,quality):
    runs=[];detail=[]
    for src,metadata in [('S01',jobs),('X04',quality)]:
        bins=z03_bins(src)
        require(bins.keys()==metadata.keys(),src+' missing run')
        for run,series in sorted(bins.items()):
            meta=metadata[run];span=float(meta['span_s']);valid=float(meta['valid_s'])
            nodes=int(meta['n']) if src=='S01' else ''
            if src=='X04':
                require(abs(float(meta['min_duration_s'])-max(5.,2*float(meta['median_dt_s'])))<=1e-6,run+' M04')
            detail.extend(common_check(run,series,span,valid))
            qn=sum(r['common'] for r in series[900])
            for scale in (60,900):
                row=dict(source=src,run_id=run,task=meta['task'] if src=='S01' else meta['method'],nodes=nodes,cards=4*nodes if nodes else 4,
                         quality=meta.get('quality','full'),family=meta.get('source_family',''),gpu_type=meta.get('gpu_type',''),
                         median_dt_s=float(meta['median_dt_s']) if src=='X04' else '',min_duration_s=float(meta.get('min_duration_s',5)),
                         qtr_n=qn,qtr_group=bucket(qn))
                runs.append(row|summarize(series[scale],scale,valid,span))
                require(runs[-1]['bins']==qn*(900//scale),run+' cardinality')
    save('runs',runs)
    save('groups',aggregate(runs))
    save('quarters',detail)
    save('exceptions',[r for r in runs if r['status']!='改善' or r['qtr_n']<=1])
    # Whole-window screening is a different question from the matched-bin masks.
    rows=[]
    for r in source('nlr/sensitivity'):
        job=jobs[r['run_id']]
        coverage=float(r['valid_s'])/float(job['span_s'])
        require(abs(coverage-float(r['coverage']))<1e-9 and job['config_id']==r['config_id'],'coverage')
        eligible=coverage>=float(r['required'])
        require(eligible==flag(r['eligible']),'coverage flag')
        rows.append(dict(run_id=r['run_id'],config_id=r['config_id'],task=job['task'],cards=int(job['n'])*4,gap_factor=int(r['gap_factor']),
                         required=float(r['required']),coverage=coverage,valid_s=r['valid_s'],span_s=job['span_s'],kept=eligible))
    require(len(unique(rows,('run_id','required','gap_factor')))==len(jobs)*4,'sensitivity cardinality')
    save('screening',rows)
    filters=[]
    for (gf,thr,config),sub in group(rows,lambda r:(r['gap_factor'],r['required'],r['config_id'])).items():
        lost=[r['run_id'] for r in sub if not r['kept']]
        filters.append(dict(gap_factor=gf,required=thr,config_id=config,task=sub[0]['task'],cards=sub[0]['cards'],
                            total=len(sub),kept=len(sub)-len(lost),lost=len(lost),lost_ids='|'.join(lost),
                            min_cov=min(r['coverage'] for r in sub),max_cov=max(r['coverage'] for r in sub)))
    save('filters',filters)
    return runs


def norm(x):
    return None if x is None or str(x).strip() in COUNT_MISSING else str(x).strip()

def savenum(x):
    if norm(x) is None:return None
    require(float(x)>0 and float(x).is_integer(),'checkpoint_interval')
    return str(int(float(x)))

def comparison(a,b):
    a=norm(a);b=norm(b)
    if a is None and b is None:return 'both_unknown'
    if a is None or b is None:return 'one_unknown'
    return 'same' if a==b else 'different'

FIELDS=('model','gpu_type','source_family','microbatch_size','sequence_length','grad_accum_steps','parallelism','save')
CHECKS=FIELDS+('method','precision','compute_dtype','global_batch_size','quantization_bits')

def configs(quality):
    cache=R/'.runtime/survey'
    with tarfile.open(cache/'X04_paper') as tar:
        lines=tar.extractfile('main_new_structure.tex').read().decode().splitlines()
    require('Main save intervals are in optimizer steps' in lines[363] and 'every 4 opt.' in lines[1199],'review paper revision')
    exports=unique(source('survey/x04_runs'))
    catalog=[x for x in json.loads((cache/'X04_catalog').read_text(encoding='utf8')) if x['workload_type']=='Training']
    require(exports.keys()==quality.keys() and len(exports)==len(catalog),'configuration keys')
    idx=unique(exports.values(),('catalog_ordinal',))
    require(len(catalog)==len(set(x['run_id'] for x in catalog)),'publication IDs')
    for i,doc in enumerate(catalog,1):
        row=idx[str(i)]
        run=row['run_id']
        q=quality[run]
        for k in ('model','gpu_type','method','source_family'):
            require(q[k]==row[k],run+' quality linkage')
        require(q['quality']==row['quality_status'] and abs(float(q['mean_W'])-float(row['mean_W']))<EPS and row['used']=='1',run+' mean')
        for k in ('checkpoint_interval','quality_status',*(set(CHECKS)-{'save'})):
            require(norm(doc.get(k))==norm(row[k]),run+' catalog differs '+k)
        row['save']=savenum(row['checkpoint_interval'])
        row['main']=q['quality']=='PASS_MAIN'
        row['mean_W']=float(row['mean_W'])
        require(row['has_stage_labels'] in ('False','') and int(row['stage_points'])==0 and row['has_stage_labels']==str(doc.get('has_stage_labels','')),run+' stage labels')
    return exports

def pair_table(exports):
    pairs=[]
    for config,sub in group(exports.values(),lambda r:tuple(r[k] for k in FIELDS)).items():
        for a,b in it.combinations(sorted(sub,key=lambda x:x['method']),2):
            if a['method']==b['method']:continue
            row=dict(left=a['run_id'],right=b['run_id'],method0=a['method'],method1=b['method'],both_main=a['main'] and b['main'],
                     quality0=a['quality_status'],quality1=b['quality_status'],**dict(zip(FIELDS,config)),
                     power0_W=a['mean_W'],power1_W=b['mean_W'],delta_W=b['mean_W']-a['mean_W'])
            for k in CHECKS:row[k+'_check']=comparison(a[k],b[k])
            row['complete']=all(row[k+'_check']=='same' for k in CHECKS if k not in ('method','quantization_bits'))
            row['negative']=row['delta_W']<0
            pairs.append(row)
    pairs.sort(key=lambda r:(r['left'],r['right']))
    save('pairs',pairs)
    main=[r for r in pairs if r['both_main']]
    counts=Counter(r[k] for r in main for k in ('left','right'))
    audit=[]
    for key,r in exports.items():
        role={'4':'主配置每4个优化器步，非事件','20':'原值20，主扫描列表未含20，逐条单位待核'}.get(r['save'],'未报，不能视为不保存')
        audit.append({k:r[k] for k in ('run_id','catalog_ordinal','quality_status','method',*FIELDS,'checkpoint_interval','precision','compute_dtype',
                                      'global_batch_size','quantization_bits','mean_W','stage_points')}|
                     dict(save_semantics=role,pair_uses=counts[key],partners='|'.join(sorted(r['right'] if r['left']==key else r['left'] for r in main if key in (r['left'],r['right'])))))
    save('settings',audit)
    summary=[]
    for (m0,m1),sub in group(main,lambda r:(r['method0'],r['method1'])).items():
        for stratum,selected in [('all',sub),('same',[r for r in sub if r['save_check']=='same']),('unknown',[r for r in sub if r['save_check']!='same'])]:
            deltas=[r['delta_W'] for r in selected]
            summary.append(dict(method0=m0,method1=m1,save_check=stratum,pairs=len(deltas),records=len({r[k] for r in selected for k in ('left','right')}),
                                complete=sum(r['complete'] for r in selected),negative=sum(d<0 for d in deltas),median_W=st.median(deltas),
                                min_W=min(deltas),max_W=max(deltas),negative_keys='|'.join(r['left']+'/'+r['right'] for r in selected if r['negative'])))
    save('pair_summary',summary)
    return main,counts,summary

def partition(records,keys,extra):
    """Screen without outcomes, then calculate both descriptions on exactly the same rows."""
    def val(r,fields):return tuple(norm(r[k]) for k in fields)
    base_groups=group(records,lambda r:val(r,keys))
    known=[r for r in records if None not in val(r,extra)]
    children=group(known,lambda r:(val(r,keys),val(r,extra)))
    repeated={k:vals for k,vals in children.items() if len(vals)>=2}
    group_counts=Counter(k[0] for k in repeated)
    locked={k:vals for k,vals in repeated.items() if group_counts[k[0]]>=2}
    before=defaultdict(list);membership={};parts=[]
    for (key,sub),vals in locked.items():
        before[key].extend(r['mean_W'] for r in vals)
        ids=frozenset(r['run_id'] for r in vals)
        parts.append((key,sub,ids))
        center=st.median(r['mean_W'] for r in vals)
        for r in vals:membership[r['run_id']]=center
    info=[];v0=[];v1=[]
    for r in records:
        key=val(r,keys);sub=val(r,extra)
        child=(key,sub)
        explanation=('缺字段' if None in sub else '子组不足2条' if child not in repeated else
                     '母组中可用子组不足2组' if child not in locked else '保留')
        line=dict(run_id=r['run_id'],parent='|'.join(key),child='|'.join(x or '?' for x in sub),
                  child_n=len(children[child]) if child in children else '',parent_qualified_children=group_counts[key],reason=explanation)
        if child in locked:
            center0=st.median(before[key]);center1=membership[r['run_id']]
            v0.append(abs(r['mean_W']-center0));v1.append(abs(r['mean_W']-center1))
            line.update(mean_W=r['mean_W'],base_center_W=center0,child_center_W=center1,dev_before_W=v0[-1],dev_after_W=v1[-1])
        info.append(line)
    data=dict(base='+'.join(keys),extra='+'.join(extra),total=len(records),base_repeat_rows=sum(len(v) for v in base_groups.values() if len(v)>=2),
              known=len(known),with_repeat_children=sum(map(len,repeated.values())),common_rows=len(membership),
              groups=len(before),children=len(locked),before_W=st.mean(v0) if v0 else '',after_W=st.mean(v1) if v1 else '')
    return data,info,parts

def same_groups(a,b):
    return {frozenset(ids) for _,_,ids in a}=={frozenset(ids) for _,_,ids in b}

def supports(exports):
    main=[r for r in exports.values() if r['main']]
    known=[r for r in main if r['save']]
    joint=('microbatch_size','grad_accum_steps')
    micro=joint[:1];acc=joint[1:];savekey=('save',)
    base=('gpu_type','method');fixed=('gpu_type','model','method')
    # A complete factorial grid, including observed zero cells and a separate unknown stratum.
    grid=[]
    for gpu in ['ALL']+sorted({r['gpu_type'] for r in main}):
        for m,g,s in it.product(*[sorted({r[k] for r in main}) for k in joint],('4','20',None)):
            ids=[r['run_id'] for r in main if (gpu=='ALL' or r['gpu_type']==gpu) and (r[joint[0]],r[joint[1]],r['save'])==(m,g,s)]
            grid.append(dict(gpu_type=gpu,microbatch_size=m,grad_accum_steps=g,save=s or 'unknown',records=len(ids),members='|'.join(ids)))
    save('cross',grid)
    results=[];members=[];cells=[];maps={}
    def add(scope,records,keys,extra):
        summary,info,parts=partition(records,keys,extra)
        branch=scope+'/'+summary['base']+'/'+summary['extra']
        require(branch not in maps,branch+' repeated')
        maps[branch]=parts
        results.append(dict(branch=branch,scope=scope,**summary))
        for i in info:members.append(dict(branch=branch,**i))
        for parent,child,ids in parts:
            cells.append(dict(branch=branch,parent='|'.join(parent),child='|'.join(child),n=len(ids),members='|'.join(sorted(ids))))
        return [r for r in records if any(r['run_id'] in p[2] for p in parts)]
    # Start with all main exports. Retain failed strata as explicit exclusions.
    locked=add('main',main,base,savekey)
    locked_micro=add('main',main,base,micro)
    add('main',main,base,acc)
    add('main',main,base,joint)
    for ex in (savekey,micro,acc,joint):
        add('main',main,fixed,ex)
        add('save_locked',locked,base,ex)
        add('save_locked',locked,fixed,ex)
    for ex in (micro,acc,joint):
        add('micro_locked',locked_micro,base,ex)
        add('micro_locked',locked_micro,fixed,ex)
    save('support',results);save('membership',members);save('members',cells)
    equivalence=[]
    for scope,choices in [('save_locked',(savekey,micro,acc,joint)),('micro_locked',(micro,acc,joint))]:
        for a,b in it.combinations(choices,2):
            x=maps[scope+'/gpu_type+method/'+'+'.join(a)]
            y=maps[scope+'/gpu_type+method/'+'+'.join(b)]
            for key,sub,ids in x:
                matches=[(key2,sub2) for key2,sub2,ids2 in y if key==key2 and ids2==ids]
                equivalence.append(dict(scope=scope,parent='|'.join(key),left='+'.join(a),right='+'.join(b),left_group='|'.join(sub),
                                        right_group='|'.join(matches[0][1]) if matches else '',members='|'.join(sorted(ids)),n=len(ids),
                                        same_members=len(matches)==1,same_partition=same_groups(x,y)))
    save('equivalence',equivalence)
    return results,equivalence


def report(runs,main,counts,summary,support,eq):
    def subset(source,quality,task='ALL',cards='ALL',q='ALL'):
        return [r for r in aggregate(runs) if (r['source'],r['quality'],r['task'],r['cards'],r['family'],r['qtr_group'])==(source,quality,task,cards,'ALL',q)]
    a=aggregate(runs)
    data='|来源与质量|任务|卡数|完整刻钟组|尺度 s|记录数|箱数|整窗 W|位置 W|长谷 W|中位数之差 W|差的中位数 W|改善/持平/变差|\n|---|---|---|---|---|---|---|---|---|---|---|---|---|\n'
    for r in sorted(a,key=lambda r:(r['source'],r['task'],str(r['cards']),r['qtr_group'],r['scale_s'])):
        if r['quality']=='PASS_LIMITED' or r['family']!='ALL' or r['qtr_group']!='ALL' and r['cards']!='ALL' or (r['cards']!='ALL' and r['task']=='ALL'):continue
        data+=('|{source} {quality}|{task}|{cards}|{qtr_group}|{scale_s}|{runs}|{bins}|{whole_W:.2f}|{position_W:.2f}|{dips_W:.2f}|'
               '{median_difference_W:+.2f}|{delta_W:+.2f}|{improved}/{ties}/{worse}|\n').format(**r)
    matched={r['run_id'] for r in runs if r['source']=='X04' and r['scale_s']==60 and r['gpu_type']=='H200' and r['quality']=='PASS_MAIN'}
    txt=f"""# Z03 与 Z05 专项复核

计算限于原 Step2 分箱和公开配置。额外读取缓存中的作者目录、论文源码核实字段，未复算传感器原流。S01 是跨节点均摊的每节点四卡合计，X04 是展示序列的四卡合计。各自内部比较，不作跨来源精度排名。相同导出可参与不同对比，不是相互独立的作业。

## Z03　保留长低谷对分钟与刻钟的作用不同

S01 的 46 次作业在共同支持上有 334 个刻钟和对应的 5010 分钟。与位置法相比，长谷法改善 45 次分钟误差和 36 次刻钟误差。N10742820 分钟反而增加 1.16 W，N10743001 刻钟增加 40.70 W。最长谷的合并候选未替换分箱规则。

LoRA 的 21 次共 64 个刻钟。只有 10 次达到至少 3 箱，共 42 箱，全为 8 卡或 16 卡。此时刻钟 MAE 中位数由 11.24 降至 10.85 W，逐作业差的中位数约 −0.29 W。8 卡组的两个中位数之差为正，逐作业差的中位数为负，两种汇总不能互换。其余 11 次的两箱组全部为 32 或 64 卡，规模效应和可用时长无法分开。扩散 64 卡仅 4 次 5 箱，3 次误差上升。单箱不验证时序。

全窗有效率由 95% 收紧至 99%，两档缺口规则各从 46 次留至 37 次。损失恰为全部 16 节点即 64 卡的 5 次 LoRA 与 4 次扩散。筛选后无法再作 64 卡比较。这里的全窗筛选与原分箱的有效秒要求分开核查。

X04 主层均来自 Reviewed training corpus。每份导出的点间隔中位数为 1.7 至 15 秒，跨记录中位 12 秒。122 份共 848 刻钟，分钟 85 份改善，刻钟仅 2 份改善、115 份持平。5 份刻钟恶化为 X04_004、025、036、057、143，前四份只保留一个刻钟。最大恶化为 X04_025 的 5.24 W。另 129 份 PASS_LIMITED 单列，35 份无完整刻钟。无箱不计误差，不能补零。

{data}
每箱以同一有效秒为权。运行内 MAE 为绝对功率差乘有效秒之和除以共同有效秒。表中方法列为运行等权中位，长谷减位置落入 ±0.00001 W 即持平。误差是已观测曲线的事后重构结果。S01 用固定 1400 W 以下连续至少 5 秒。X04 按 M04 用导出中点功率低于时间中位一半，连续时长至少 max(5 秒, 2 倍导出间隔中位)。位置均为观测跨度的 10%、80%、10%。所有时刻按共同观测起点算经过秒。

## Z05　名义匹配、重复使用和联动

全量 251 份与原质量表、作者目录逐键核对。主层 122 份，按模型、卡型、来源族、微批、序长、梯度累积、并行和保存字段归组。保留两侧同缺的历史配对以追踪反例，缺失不算控制成功。90 对用到 {len(counts)} 份，其中 {sum(v==2 for v in counts.values())} 份各两次，30 份一次，17 份未配。微批分支也有 105 份，但二者只重合 {len(set(counts)&matched)} 份。训练精度仅 1 对明确相同，12 对单边缺，77 对两侧缺。计算数据类型 90 对两侧全缺，完整匹配为零。

|差值顺序|保存字段|对数|负值数|中位 W|最低 W|最高 W|
|---|---|---|---|---|---|---|
"""
    for r in summary:
        txt+='|{method1} − {method0}|{save_check}|{pairs}|{negative}|{median_W:.2f}|{min_W:.2f}|{max_W:.2f}|\n'.format(**r)
    txt+="""
全参对 LoRA 或 QLoRA 的 8 个反向差均来自保存间隔未知的 H200 四个模型组。去掉这些组后不能把剩余正差归因于保存频率。已报保存字段的 QLoRA 减 LoRA 仍有两例负值。

[作者论文](https://arxiv.org/abs/2610.38315v1) 源包 main_new_structure.tex 第 364、1200、1224 行说明主采集的保存间隔按优化器步计，主配置间隔 4 步。它不是秒数、梯度微步数、保存持续时间或激活重算开关。论文主扫描列 1、2、4、8、16，导出中 20 超出该表。保留 20 原值作分组标签，不据此判错或认定每 20 步实际触发保存。目录没有逐次执行日志。主层无阶段点，需日志才能核对实际时刻、成功更新和边界。

主层 16 份未报保存间隔。其余 106 份中，15 份 H100 与 2 份 A100 在各自母组内只有单一保存档。H200 共 89 份，其中 80 份为微批 8、累积 4、保存 4，9 份为微批 1、累积 32、保存 20。全部主层报告全局批量 32，名义乘积不证明有效词元一致。后 9 份中序长还出现 256 与 512。

按卡型与方式划母组，先保留不少于两份的子组，再要求每个母组至少两个可用子组，固定运行集合后重算母组和子组中位数。89 份内的微批、累积、二者组合和保存分组逐份成员集合相等。逐份取功率距相应组中位数的绝对差后等权平均，四种划分都从 69.82 变为 47.42 W。微批分支 105 份从 102.36 变为 84.36 W，不能与 89 份之差比较。再固定模型时，卡型×模型×方式无重复，统计量留空。

要单独识别保存配置，至少须在同一微批×累积下补另一档保存，如 8×4 配 20 或 1×32 配 4。要分开微批与累积，还缺 1×4 或 8×32 在相同保存值的交叉点。需在同一模型、卡型、方法、软件、并行与工作量定义下重复，并跟踪全局批量和有效词元变化。现有资料只支持配置组合描述，不能分派独立系数或判定节能。

## 数据字典与复核路径

所有表均在本目录。空字段表示不适用或未观测。结尾 W 表示瓦，s 表示秒，kWh 表示千瓦时。n 或计数名为条数，coverage、retained 均为 0 至 1 的比例。复核表见 ../../audit/check_z35.csv。

* runs.csv 每个 run_id × scale_s 一行。task 在 S01 是 LoRA 或 SD 扩散，在 X04 是训练方式。nodes、cards 为名义节点和卡数，family、quality、gpu_type 为来源族、层级、卡型。qtr_n 和 qtr_group 是共同完整刻钟数和 0、1、2、3+ 分组，分钟沿用刻钟分组。origin 固定零。bins、native_n 是共同比较和单尺度可用箱数。noncommon 为单尺度可用但未匹配的部分。tail 为不足整箱的尾段，coverage_reject 只计整箱覆盖不足。valid_s 为共同有效秒，full_valid_s 与 span_s 为全窗有效秒和跨度。retained_valid 和 retained_span 分母分别为两者。median_dt 与 min_duration 为展示间隔中位和最低长谷时长。
* whole、position、dips 是整窗、位置、位置加长谷。三者的 _W 是 MAE，_abs_kWh 为逐箱绝对电量差之和，_peak_bias_W 为重构最大值减实测最大值，peak_s 是峰值箱起点。worst_s 为最大绝对功率误差的箱起点，worst_W、worst_actual_W、worst_est_W 为误差、实测、重构。并列取首箱。delta_W 为长谷减位置，status 为相对改善判定。exceptions.csv 列非改善或完整刻钟至多一个的运行尺度。
* quarters.csv 每运行的刻钟或尾箱一行，common 表示合格且内含 15 个合格分钟。gap_s 是未覆盖秒，resid 是分钟合计减父箱的秒数或相应电量差，尾箱也查闭合。groups.csv 各筛选组合一行，ALL 为该维合计，不跨重复分组累加。total 包括无箱，runs 为可比较数。误差与峰值偏差默认运行中位数，_mean_W 为等权平均，_seconds_W 按有效秒。delta_W 为逐运行差中位数，median_difference_W 为两方法中位数之差，delta_mean_W 为逐运行差均值。improved、ties、worse 为改善、持平、变差数，worst_change 为最大恶化。绝对电量差、尾段和箱数跨记录求和，留存比例取有箱记录中位。
* screening.csv 每作业、缺口倍数 gap_factor 和覆盖下限 required 一行，filters.csv 按配置 config_id 汇总通过 kept 与流失 lost、具体键 lost_ids 和覆盖范围。来源 nlr/sensitivity，另对照 nlr/filters。分箱来源 nlr 或 extension 的 bins，匹配汇总只查 simplification 的 matched。
* settings.csv 每份导出一行，catalog_ordinal 是作者训练目录序号，checkpoint_interval 原值，save 将整数样式统一，save_semantics 记口径。microbatch_size 为每副本每微步样本数、grad_accum_steps 为累积微步数、sequence_length 为报告序长、global_batch_size 为名义全局批量。precision 和 compute_dtype 分开，quantization_bits 为量化位数。pair_uses 和 partners 只计主层两侧。
* pairs.csv 每候选对一行，both_main 标主层。功率差为 right 减 left。各 check 列 same、different、one_unknown、both_unknown 分别为已知相同、已知不同、单边缺、两边缺。no 不推定精度。complete 要求除方法和量化实现外所有控制项已知相等。pair_summary.csv 主层按方法及保存状态汇总，all 含未知，same 限已报相同，unknown 为未知，negative_keys 追踪反向。
* cross.csv 每卡型×微批×累积×保存一行，含空组合。support.csv 每分支一行，main 为主层，save_locked 和 micro_locked 分别锁定保存与微批支持。base 和 extra 对应母组键与新增字段，base_repeat_rows、known、with_repeat_children、common_rows 分别是母组有重复、字段已知、子组有重复、最终共同支持数。groups、children 为可用母组与子组数。before_W、after_W 为同支持下加入字段前后的平均绝对偏离。membership.csv 每条候选在各分支的母组、子组、筛选原因及中位距离。members.csv 每个合格子组一行。equivalence.csv 在同一母组中按运行集合比较分组成员和整套划分，不以组数相同推等价。

S01 归属见执行包 reference/NLR_NOTICE.md。X04 使用 Wang 等公开的 [LLM-PowerTrace](https://github.com/systems-power-review/AI-power-trace-explorer) 数据，按 CC BY 4.0 标注，本次作筛选、分组、误差重算和释义。复核层次为明细重算与原论文对照。
"""
    (OUT/'report.md').write_text(txt,encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='.')
    OUT=Path(parser.parse_args().out)/'results/z35'
    OUT.mkdir(parents=True,exist_ok=True)
    jobs=unique(r for r in source('nlr/jobs') if r['window_kind']=='full')
    quality=unique(source('extension/quality'))
    runs=z03(jobs,quality)
    exports=configs(quality)
    main,counts,summary=pair_table(exports)
    support,equivalence=supports(exports)
    report(runs,main,counts,summary,support,equivalence)
    print('Z03 Z05 offline',len(runs),'run scales',len(main),'main pairs',len(counts),'unique records')

