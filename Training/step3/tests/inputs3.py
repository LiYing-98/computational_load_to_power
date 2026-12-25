"""P07 independent checks, standard library only. No calculation module imports."""
from pathlib import Path
from collections import defaultdict,Counter
from math import fsum
import csv,argparse,hashlib,statistics
parser=argparse.ArgumentParser()
parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[3])
parser.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
a=parser.parse_args()
old=a.repo.resolve()/'Training/step2'
out=a.out.resolve()
def get(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def hist(name):return get(old/(name+'.csv'))
def table(n):return get(out/'results/cost'/(n+'.csv'))
def by(rows,*keys):
    index=defaultdict(list)
    for r in rows:index[tuple(r[k] for k in keys)].append(r)
    return index
def one(rows,k='run_id'):
    d={r[k]:r for r in rows}
    assert len(rows)==len(d)
    return d
def split(s):return set(s.split('|')) if s else set()
rechecks=[]
def test(s,k,metric,ref,got,method,where,unit='条',eps=0):
    r,g=float(ref),float(got)
    d=g-r
    rechecks.append(dict(task='P07',source=s,key=k,metric=metric,domain={'S01':'每节点四卡','X04':'四卡导出','S15a':'单板'}.get(s,'输入记录'),
          unit=unit,weight='行内复算',method=method,reference=ref,computed=got,delta=format(d,'.12g'),tolerance=eps,
          basis='整数或字段集合严格相等' if eps==0 else '原表约12位有效数字，允许分箱及商式累计舍入',
          verdict='PASS' if abs(d)<=eps else 'FAIL',evidence='results/'+where+'.csv'))
def check_power(src,key,metric,ref,got,method):
    test(src,key,metric,ref,got,method,'cost/peer_checks','W',1e-6)
pairs=table('peer_checks')
board=one([r for r in hist('boards/runs') if r['source_version_id']=='S15a'])
win=one([r for r in hist('boards/windows') if r['source_version_id']=='S15a' and r['window_kind']=='core' and r['primary']=='True'])
work=one([r for r in hist('boards/work') if r['window_id'].endswith('-core')])
assert set(work)==set(win)
sets=by([r for r in board.values() if r['phase']=='core'],'config_id','hardware_id')
test('S15a','versions','有三个版本字段的调用',sum(int(r['calls']) for r in table('s15_versions') if r['driver'] and r['transformers'] and r['torch']),
     sum(all(r[k] for k in ('driver','transformers','torch')) for r in board.values()),'逐调用查原运行记录','cost/s15_versions')
jobs=hist('nlr/jobs')
jobindex=by(jobs,'window_kind','config_id')
pred={}
summary=defaultdict(list)
for r in pairs:
    k=r['run_id']
    method=r['window']
    tag=k+'/'+method
    if method=='core':
        source='S15a'
        b=board[k]
        keys={p['run_id'] for p in sets[b['config_id'],b['hardware_id']]}
        assert all(len({board[j][f] for j in keys})==1 for f in ('driver','torch','transformers','precision','optimizer','microbatch','sequence_length','batch_pool','session_id'))
        e={j:float(win[j]['valid_kWh'])*3600000 for j in sorted(keys)}
        t={j:float(win[j]['end_s'])-float(win[j]['start_s']) for j in sorted(keys)}
        weights={j:t[j]/int(work[j]['completed']) for j in sorted(keys)}
        obs={j:e[j]/t[j] for j in sorted(keys)}
        use=sorted(keys-{k})
        ratio=fsum(obs[j]*weights[j] for j in use)/fsum(weights[j] for j in use)
        check_power(source,tag,'按单位秒加权',r['ratio_W'],ratio,'原窗口能量与起止重算功率，按每单位墙钟加权')
    else:
        source='S01'
        z=jobindex[method,r['config']]
        obs={p['run_id']:float(p['group_kWh'])*3600000/(int(p['n'])*float(p['valid_s'])) for p in z}
        use=sorted(set(obs)-{k})
    assert set(use)==split(r['other_ids']) and k not in use and len(use)==int(r['other_n'])
    val=fsum(obs[j] for j in use)/len(use)
    if method=='full':pred[k]=val
    check_power(source,tag,'留一参考功率',r['ref_W'],val,'剔除目标后从其他作业组电量或单板计数器重算')
    check_power(source,tag,'留一绝对差',r['ref_abs_W'],abs(obs[k]-val),'独立复算后与原实测重算值求差')
    summary[(source,method)].append((abs(obs[k]-val),100*abs(obs[k]-val)/obs[k]))
orig=by([r for r in hist('nlr/bins') if r['origin_s']=='0' and r['representation']=='whole' and r['common']=='True'],'run_id','scale_s')
for r in table('scale_checks'):
    k,w=r['run_id'],r['scale_s']
    records=orig[k,w]
    assert split(r['firsts'])=={str(int(float(q['bin_start_s']))) for q in records}
    seconds=fsum(float(q['valid_s']) for q in records)
    ea=[abs(float(q['actual_kWh'])*3600000-pred[k]*float(q['valid_s'])) for q in records]
    absw=fsum(ea)/seconds
    aper=100*fsum(d*float(q['valid_s'])/(3600000*float(q['actual_kWh'])) for d,q in zip(ea,records))/seconds
    summary[('S01',w)].append((absw,aper))
    for key,v,u in [('MAE_W',absw,'W'),('MAPE_pct',aper,'%')]:
        test('S01',k+'/'+w,key,r[key],v,'直接读取原刻钟或分钟 common 表的 kWh 及有效秒','cost/scale_checks',u,1e-6)
for r in table('peer_summary'):
    key=r['scenario'],r['window']
    if key not in summary:continue
    for j,(m,u) in enumerate([('MAE_W','W'),('MAPE_pct','%')]):
        test(key[0],'/'.join(key),m,r[m],statistics.mean(v[j] for v in summary[key]),'先在各自支持内重算再按作业等权','cost/peer_summary',u,1e-6)
x=one([r for r in hist('survey/x04_runs') if r['quality_status']=='PASS_MAIN'])
xs=one([r for r in table('x04_match') if r['quality']=='PASS_MAIN'])
assert set(xs)==set(x) and all(p['duplicate_of']=='' for p in x.values())
for field in ('source_run_sha256','watts_sha256','trace_sha256'):
    assert len({p[field] for p in x.values()})==len(x)
joint=by(list(x.values()),'model','method','gpu_type')
for k,r in x.items():
    assert r['parallelism'].startswith('DP=1,') and int(r['gpu_count'])==4
    test('X04',k,'名义批量',xs[k]['derived_gb'],int(r['microbatch_size'])*int(r['grad_accum_steps']),'按原配置 DP=1，乘积核修订映射','cost/x04_match','样本/更新')
    test('X04',k,'模型方法卡型同组其他记录',xs[k]['same_model_method_gpu'],len(joint[r['model'],r['method'],r['gpu_type']])-1,'原目录联合分组后减本条','cost/x04_match')
    assert xs[k]['strict_other_n']=='0' and len(joint[r['model'],r['method'],r['gpu_type']])==1
    if xs[k]['save']:assert int(xs[k]['save'])==int(float(r['checkpoint_interval']))
masks={q:{r['model'] for r in x.values() if r['gpu_type']=='H200' and r['checkpoint_interval']!='Not reported' and int(float(r['checkpoint_interval']))==q} for q in [4,20]}
test('X04','H200','两类保存标签的模型交集',0,len(masks[4]&masks[20]),'按原目录保存标签分组','cost/x04_joint','种')
donors=one(table('strict_donors'))
assert set(donors)==set(pred)|set(x)
for k,d in sorted(donors.items()):
    if k in x:
        # No two main records share the three coarsest keys. A stricter conjunction cannot create a peer.
        r=x[k]
        n=len(joint[r['model'],r['method'],r['gpu_type']])-1
    else:
        # The historical S01 run record has no bound precision key.
        assert 'prec' in split(d['incomplete_keys']) and 'precision' not in get(old.parent/'step1/nlr/runs.csv')[0]
        n=0
    test('X04' if k in x else 'S01',k,'严格同配参考数',d['other_n'],n,'必要条件缺失或三键无重复','cost/strict_donors')
table0=one(hist('revision/results/inputs'),'input_id')
traced=one(table('lineage'),'input_id')
assert set(table0)==set(traced)
sourcekeys=set()
for r in hist('revision/results/input_map'):
    assert str(r['source_row']) in split(traced[r['input_id']]['old_rows'])
    sourcekeys.add(int(r['source_row']))
test('修订','lineage','覆盖旧表行',len(hist('results/inputs')),len(sourcekeys),'追溯修订映射中互异行号','cost/lineage')
inputs=get(out/'results/inputs.csv')
dec=get(out/'results/decisions.csv')
ed=by(inputs,'scope','parent_key','route')
avail=by(table('availability'),'scenario','goal','route')
assert set(ed)==set(avail)
abl=by(table('ablation'),'scenario','goal','route')
for r in dec:
    key=r['scenario'],r['goal'],r['route']
    ix='/'.join(key)
    typ=r['scenario'].split('-')[0]
    items=ed[key]
    rows=avail[key]
    req={q['input_key'] for q in items if q['kind']!='optional'}
    assert len(items)==len(set(p['input_key'] for p in items))
    assert len(rows)==int(r['n_total'])==len(set(p['run_id'] for p in rows))
    complete={q['run_id'] for q in rows if req<=split(q['available'])}
    assert all(split(q['missing_fields'])==req-split(q['available']) and q['target_power_as_input']=='0' for q in rows)
    test(typ,ix,'可算记录数',r['n_usable'],len(complete),'原始叶子集合与可见字段作差','decisions')
    for kind,v in [('user','user_fields_n'),('lookup','lookup_n'),('cal','calibration_n'),('condition','assumptions_n')]:
        test(typ,ix,v,r[v],len({e['input_key'] for e in items if e['kind']==kind}),'按依赖类型去重','decisions','类')
    if r['evidence_level']=='严格条件':
        assert all(split(q['missing_fields'])-split(q['unverified_conditions']) for q in rows)
    if r['goal']=='batch':
        assert all(int(q['value'])==int(float(x[q['run_id']]['global_batch_size'])) for q in rows)
    wrong=0
    for z in abl[key]:
        remain={e['input_key'] for e in items if e['group']!=z['removed_group']}
        new=sum(req<=remain&split(q['available']) for q in rows)
        if new!=int(z['usable_n']):wrong+=1
    test(typ,ix,'删除复核不一致数',0,wrong,'逐条取删除后的可见字段交集','cost/ablation')
for c in table('joint_cost'):
    ce=[q for q in inputs if q['scope']==c['scenario'] and q['route']==c['route'] and q['tier']=='严格条件']
    for k,f in [('user','n_user'),('cal','n_cal'),('lookup','n_lookup')]:
        test(c['scenario'].split('-')[0],c['scenario']+'/'+c['route'],f,c[f],len({q['input_key'] for q in ce if q['kind']==k}),'跨目标依赖的字段并集','cost/joint_cost','类')
for r in get(out/'audit/up_cost.csv'):
    p=a.repo.resolve()/r['path']
    assert p.stat().st_size==int(r['bytes']) and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
with (out/'audit/check_cost.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,list(rechecks[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rechecks)
fails=[r for r in rechecks if r['verdict']=='FAIL']
print(len(rechecks),'checks',len(fails),'failures')
if fails:raise ValueError(fails[:2])
