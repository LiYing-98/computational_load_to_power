"""Read-only retrospective replay. The point/anchor watt labels are used only in diagnostics."""
from pathlib import Path
import csv
import hashlib
import json
import math
import os
from collections import Counter
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
S = 'step8/'
E = 'step8_exp_1_2/'
LEVELS = ('L0', 'L0A', 'L1', 'L2', 'L3', 'L4')
OK = 'observed_neighbourhood'
CAND = 'B3_extra_trees'
BINS = [0, .10, .25, .50, .75, .90, 1]
LABELS = ['0–10%', '10–25%', '25–50%', '50–75%', '75–90%', '90–100%']
GROUP = 'model_id gpu_model num_gpus weight_precision tensor_parallel data_parallel expert_parallel task seed'.split()
FIXED = """path_workload_variant meta_endpoint_type meta_burstiness meta_request_rate
meta_max_concurrency meta_max_output_tokens meta_max_num_batched_tokens deployment_recipe_sha256
prov_config_revision prov_planned_prompt_template_sha256 prov_planned_base_input_lengths_sha256
prov_planned_request_list_sha256 prov_planned_dataset_revision prov_planned_tokenizer_revision""".split()
PAIR_KEYS = """pair_id model_id scan_group_id reference_curve_id ref_paper_row_id point_paper_row_id
api_support_status rho_request k_hat P_ref_total_W P_point_total_W""".split()
ROUTES = dict(A0='g_const_W', A1='g_linear_W', A2='g_comb_offline_W',
              A3='g_cond_W', A4='g_point_hat_W', B1_ridge='g_B1_W')
TRANSFER = 'not_yet_validated'


def require(valid, message):
    if not valid:
        raise ValueError(message)


def same(x, y, label):
    require(np.allclose(x, y, rtol=1e-10, atol=1e-6, equal_nan=False), label)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class Inputs:
    def __init__(self):
        self.sources = []

    def load(self, path, key, use, predicts=False, expected=None):
        p = (REPO/path).resolve()
        require(p.is_relative_to(REPO) and p.is_file(), path)
        h = sha(p)
        if expected:
            require(h == expected, '冻结摘要不符 ' + path)
        self.sources.append(dict(path=path, key=key, use=use, enters_prediction=predicts, sha256=h))
        if p.suffix == '.parquet':
            return pd.read_parquet(p)
        if p.suffix == '.csv':
            return pd.read_csv(p, encoding='utf-8-sig')
        if p.suffix == '.json':
            return json.loads(p.read_bytes())
        raise ValueError(path)


def index(df, key):
    require(df[key].notna().all() and df[key].is_unique, '缺失或重复键 ' + key)
    return df.set_index(key, drop=False).sort_index()


def group_id(values):
    content = json.dumps(list(values), ensure_ascii=False, separators=(',', ':'))
    return 'SG_' + hashlib.sha256(content.encode()).hexdigest()[:12]


def audit_runs(stable, master, split):
    frozen = index(master, 'paper_row_id')
    split = index(split, 'paper_row_id')
    d = index(stable, 'paper_row_id')
    require(len(d) == 565 and d.index.equals(frozen.index) and d.index.equals(split.index), '原运行主键集合')
    require(d.run_key.is_unique and d.is_stable.all() and d.in_step8.all(), '稳态运行')
    require((d.groupby('model_id').split.nunique() == 1).all(), '按模型隔离')
    for x in ('run_key', 'diag_model_id', 'split', 'x_protocol_task'):
        require((d[x] == frozen[x]).all() and (d[x] == split[x]).all(), x)
    require((d.model_id == d.diag_model_id).all() and (d.task == d.x_protocol_task).all(), '模型/任务')
    require((d.gpu_model == frozen.x_hardware_gpu_model).all() and
            (d.num_gpus == frozen.x_hardware_num_gpus).all(), '硬件')
    require((d.C == frozen.x_deployment_max_num_seqs).all(), '并发上限')
    for level in LEVELS:
        k = 'eligible_' + level
        require((d[k] == frozen[k]).all(), k)
    d = d[d.split == 'confirmatory'].copy()
    require(len(d) == 116 and d.model_id.nunique() == 6, '历史确认范围')
    require((d.steady_state_duration_seconds >= 20).all() and (d.r_B >= .85).all(), '稳态时长或填充')
    for row in d.to_dict('records'):
        fields = json.loads(row['run_key'])
        require(len(fields) == 10 and all(row[k] == v for k, v in fields.items()), '十字段身份')
        require(group_id(row[k] for k in GROUP) == row['scan_group_id'], '九字段扫描组')
        require(row['meta_num_prompts'] == row['num_request_repeats'] * int(
            json.loads(row['path_workload_variant'])['num_requests']), '请求长度与重复次数')
    require((d.meta_num_prompts == d.completed_requests).all(), '有限请求完成数')
    require((d.meta_request_rate == 'inf').all() and (d.meta_endpoint_type == 'openai-chat').all(),
            '在线有限请求且不限制注入速率')
    by_group = d.groupby('scan_group_id')
    require(by_group.ngroups == 16 and by_group[GROUP+FIXED].nunique(dropna=True).le(1).all().all(),
            '组内静态信息冲突')
    same(d.P, frozen.loc[d.index].P_total, 'Step8 与扩展版实测标签')
    same(d.P, d.steady_state_energy_joules / d.steady_state_duration_seconds, 'P 能量/时长')
    same(d.Q_tok, d.steady_state_energy_joules / d.energy_per_token_joules /
         d.steady_state_duration_seconds, 'Q_tok')
    same(d.avg_output_len, d.total_output_tokens / d.completed_requests, '全程平均输出长度')
    same(d.Q, d.Q_tok / d.avg_output_len, 'Q 估计')
    same(d.B, d.avg_batch_size, '批量')
    same(d.r_B, d.B / d.C, '填充率')
    runs = d[['paper_row_id', 'run_key', 'split', 'scan_group_id'] + GROUP + FIXED +
             ['C', 'num_request_repeats', 'meta_num_prompts', 'completed_requests',
              'steady_state_energy_joules', 'steady_state_duration_seconds', 'energy_per_token_joules',
              'total_output_tokens', 'avg_output_len', 'meta_request_throughput', 'meta_duration',
              'prov_config_status', 'prov_tokenization_status', 'prov_effective_status']].copy()
    runs['meta_request_rate'] = 'unbounded'
    runs['service_mode'] = 'online_finite'
    runs['plan_req_s'] = None
    runs['accepted_req_s'] = None
    runs['in_flight'] = None
    runs['queued'] = None
    runs['avg_batch_size'] = d.B
    runs['fill_ratio'] = d.r_B
    runs['Q_tok_s'] = d.Q_tok
    runs['Q_est_req_s'] = d.Q
    runs['P_total_W'] = d.P
    runs['missing_runtime'] = '无外部计划率、同窗接纳、在途和排队证据；全程完成数与平均批量另列'
    return d, runs


def parents(pred, level, info, runs):
    """Absolute-table row identity and target inverse transform, separately for every endpoint."""
    ab = index(pred, 'paper_row_id')
    require(len(ab) == info['n_rows'] and ab.model_id.nunique() == info['n_models'], '回执范围')
    require(ab.index.equals(runs.index[runs['eligible_'+level].astype(bool)]), '可用父行与资格不一致')
    for k in ('fit_id','target_strategy','level','algorithm','role'):
        require((ab[k] == info[k]).all(), level + ' ' + k)
    for k in ('model_id','diag_model_id','num_gpus','run_key'):
        require((ab[k] == runs.loc[ab.index,k]).all(), level + ' ' + k)
    factor = ab.num_gpus if info['target_strategy'] == 'G-perGPU' else 1.
    require(info['target_strategy'] in ('G-perGPU','T-total'), '未知目标逆变换')
    same(ab.y_pred_total, factor * ab.y_pred_native_target, '冻结预测已有组总 W')
    require(np.isfinite(ab.y_pred_total).all() and (ab.y_pred_total > 0).all(), '无效绝对输出')
    return ab


def source_pairs(runs, raw, refs, predictions):
    rc = index(refs, 'reference_curve_id')
    x = index(raw[raw.split == 'confirmatory'], 'pair_id')
    anchor = x[x.is_reference_anchor]
    require(len(anchor) == len(runs) and set(anchor.ref_paper_row_id) == set(runs.index)
            and (anchor.ref_paper_row_id == anchor.point_paper_row_id).all(), '历史自锚点')
    nonself = x[~x.is_reference_anchor]
    require((nonself.C_point < nonself.C_ref).all(), '并发顺序')
    legal = nonself[nonself.Q_point < nonself.Q_ref]
    excluded = nonself[nonself.Q_point >= nonself.Q_ref][
        'pair_id ref_paper_row_id point_paper_row_id scan_group_id C_point C_ref Q_point Q_ref'.split()].copy()
    excluded['reason'] = 'Q_point>=Q_ref'
    q = predictions[(predictions.split == 'confirmatory') & (predictions.support == 'full')]
    b3, b1 = [index(q[q.candidate_id == c], 'pair_id') for c in (CAND, 'B1_ridge')]
    require(len(b3) == 415 and b3.index.equals(b1.index) and b3.index.equals(legal.index), '全量配对全集')
    for c in legal.columns.intersection(b3.columns):
        require((b3[c] == legal[c]).all() and (b1[c] == legal[c]).all(), '历史配对同源不符 '+c)
    require((b3.ref_paper_row_id != b3.point_paper_row_id).all() and
            not b3.duplicated(['ref_paper_row_id','point_paper_row_id']).any(), '非自配对唯一性')
    require((b3.C_point < b3.C_ref).all() and (b3.Q_point < b3.Q_ref).all(), '同向负荷条件')
    require((b3.Q_point > 0).all() and (b3.k_hat > 0).all(), '无效功率比或吞吐量')
    require(list(b3.api_support_status.value_counts().sort_index().items()) ==
            sorted({OK:330,'unobserved_reference_configuration':50,'outside_observed_rho_range':24,
                    'sparse_rho_neighbourhood':11}.items()), '相对支持范围')
    require((b3.ref_repeats.ne(b3.point_repeats) == b3.repeat_count_changed).all(), '重复数变化')
    for side in ('ref', 'point'):
        ids = b3[side + '_paper_row_id']
        for fld, col in [('run_key',side+'_run_key'), ('C','C_'+side), ('Q','Q_'+side),
                         ('P','P_'+side+'_total_W'), ('Q_tok','Q_tok_'+side),
                         ('B','B_'+side), ('num_request_repeats',side+'_repeats'),
                         ('num_gpus','gpu_count'), ('avg_output_len',side+'_output_len'),
                         ('steady_state_duration_seconds',side+'_duration_s')] + [
                             (a,a) for a in ('split','scan_group_id','model_id','diag_model_id','task','gpu_model')]:
            require(ids.map(runs[fld]).eq(b3[col]).all(), '上游父记录冲突 '+col)
    for k in ['ref_paper_row_id','model_id','scan_group_id','task','split','C_ref','gpu_count','gpu_model']:
        require(b3.reference_curve_id.map(rc[k]).eq(b3[k]).all(), '参考曲线清单 '+k)
    same(b3.rho_request, b3.Q_point / b3.Q_ref, 'ρ')
    same(b3.k_power, b3.P_point_total_W / b3.P_ref_total_W, 'k')
    same(b3.P_hat_independent_W, b3.k_hat * b3.P_ref_total_W, 'A3 与原始锚点对照')
    b3 = b3.copy()
    b3['k_B1'] = b1.k_hat
    b3['rho_bin'] = pd.cut(b3.rho_request, bins=BINS, labels=LABELS).astype(str)
    return b3, excluded


def model_only(ref_w, point_w, rho, ratio, ridge, support):
    """No measured powers in this calculation. Inputs are aligned vectors."""
    return dict(g_const_W=ref_w, g_linear_W=rho*ref_w, g_comb_offline_W=ratio*ref_w,
                g_comb_supported_W=np.where(support, ratio*ref_w, np.nan),
                g_point_hat_W=point_w, g_B1_W=ridge*ref_w)


def match(b3, ab, level):
    """Join by original paper-row identity. Reject a conflicting parent rather than fuzzy-matching."""
    for side in ('ref','point'):
        keys = b3[side+'_paper_row_id']
        use = keys.isin(ab.index)
        for k, col in [('run_key',side+'_run_key'),('model_id','model_id'),
                       ('diag_model_id','diag_model_id'),('num_gpus','gpu_count')]:
            require(keys[use].map(ab[k]).eq(b3.loc[use,col]).all(), level+' '+side+' '+k)
    r = b3.ref_paper_row_id.map(ab.y_pred_total)
    t = b3.point_paper_row_id.map(ab.y_pred_total)
    both = r.notna() & t.notna()
    require(r.notna().equals(t.notna()), '本冻结样本存在单端外缺，需单列适用范围')
    supported = both & b3.api_support_status.eq(OK)
    forecast = model_only(r, t, b3.rho_request, b3.k_hat, b3.k_B1, supported)
    f = b3[PAIR_KEYS].copy()
    f.insert(0, 'level', level)
    f['g_ref_hat_W'] = r
    f['g_point_hat_W'] = t
    f['g_comb_offline_W'] = forecast['g_comb_offline_W']
    f['g_comb_supported_W'] = forecast['g_comb_supported_W']
    # Only here do measured powers enter arithmetic (the A3 comparator and retrospective scoring).
    f['g_cond_W'] = b3.P_ref_total_W * b3.k_hat
    f['e_ref_W'] = b3.k_hat * (r - b3.P_ref_total_W)
    f['e_ratio_W'] = (f.g_cond_W - b3.P_point_total_W).where(both)
    f['e_comb_W'] = f.g_comb_offline_W - b3.P_point_total_W
    for k,v in forecast.items():
        f[k] = v
    for c in ('diag_model_id ref_run_key point_run_key gpu_model gpu_count task C_ref C_point Q_ref Q_point '
              'ref_repeats point_repeats repeat_count_changed comparison_quality rho_bin k_power k_B1').split():
        f[c] = b3[c]
    f['matched_both'] = both
    f['api_returnable'] = supported
    f['missing_absolute'] = np.where(both,'','两端均缺，详见 gpu_parents.csv 的 '+level+' 资格及缺失特征')
    f['cut_measured_W'] = b3.P_ref_total_W-b3.P_point_total_W
    f['cut_A2_W'] = r - f.g_comb_offline_W
    f['cut_error_W'] = f.cut_A2_W - f.cut_measured_W
    f['sq_ref_W2'] = f.e_ref_W**2
    f['sq_ratio_W2'] = f.e_ratio_W**2
    f['cross_W2'] = 2*f.e_ref_W*f.e_ratio_W
    f['interaction'] = np.select([~both, f.cross_W2<0, f.cross_W2>0],
                                 ['', 'cancel','reinforce'],default='zero')
    f['info_mode'],f['kind'],f['formal'] = 'X','historical_combination',False
    f['fixed_arrival_transfer'] = TRANSFER
    f['Q_origin'] = 'estimated_request_throughput'
    for field in ['plan_req_s','accepted_req_s','in_flight','queued','completed_requests','avg_batch_size']:
        for s in ('ref','point'):
            f[s+'_'+field] = None  # populated available endpoint observations in build()
    y=f[both]
    same(y.e_comb_W,y.e_ref_W+y.e_ratio_W,'A2 逐对误差分解')
    same(y.e_comb_W**2,y.sq_ref_W2+y.sq_ratio_W2+y.cross_W2,'A2 逐对平方分解')
    same(y.cut_error_W,(r[both]-y.P_ref_total_W)-y.e_comb_W,'A2 削减误差分解')
    return f


def prepare():
    src = Inputs()
    frozen = src.load(E+'00_protocol/frozen_sources.json','snapshot','冻结来源链')
    def upstream(key, join, purpose):
        cfg=frozen[key]
        return src.load(cfg['path'],join,purpose,False,cfg['sha256'])
    master = upstream('master','paper_row_id','回查分层资格、部署、计量标签')
    contract = upstream('contract','levels','核对事前特征与资格规则')
    require(contract['master_sha256'] == frozen['master']['sha256'],'主表摘要')
    runs,run_rows = audit_runs(upstream('stable','paper_row_id','上游稳定运行同组证据与功率、请求速率复算'),
                               master,upstream('split','paper_row_id','历史划分与具体模型隔离'))
    receipt = src.load(E+'04_evaluation/evaluation_receipt.json','predictions_sha256','冻结预测表摘要')
    lock = src.load(E+'03_modeling/candidate_lock.json','primary','复核已锁相对模型',False,receipt['lock_sha256'])
    require(lock['primary']==CAND and lock['level_winners']['full']['B1']=='B1_ridge','相对候选')
    pred = src.load(E+'04_evaluation/predictions.parquet','split+support+candidate_id+pair_id',
                    'B3 和 B1 的 k 估计，历史 ρ 与功率真值分别供 X 和评分',True,receipt['predictions_sha256'])
    b3,excluded = source_pairs(runs,upstream('pairs','pair_id','重建配对母集与排除'),
                               upstream('references','reference_curve_id','检查参考身份'),pred)
    abs_receipt = src.load(S+'08_confirmatory/predictions_frozen_receipt.json','role','确认绝对模型表和 SHA-256')
    require(abs_receipt['status']=='PASS','绝对输出回执')
    pieces=[];layers=[];details=[]
    for level in LEVELS:
        info,=[a for a in abs_receipt['records'] if a['role']=='Candidate_'+level]
        p=src.load(S+info['relative_path'],'paper_row_id','冻结 '+level+' 绝对组功率 W',True,info['prediction_sha256'])
        ab=parents(p,level,info,runs)
        f=match(b3,ab,level)
        for s in ('ref','point'):
            for col in ['completed_requests','avg_batch_size']:
                f[s+'_'+col] = b3[s+'_paper_row_id'].map(runs[col])
        pieces.append(f)
        fields=contract['levels'][level]['columns']
        layers.append({k:info[k] for k in ['level','algorithm','target_strategy','fit_id','prediction_sha256',
                                             'n_rows','n_models']} |
                      dict(n_features=len(fields),features='|'.join(fields),n_both=int(f.matched_both.sum()),
                           n_supported=int(f.api_returnable.sum()),total=len(f)))
        a=master.set_index('paper_row_id').loc[runs.index,fields].isna()
        for pid in runs.index:
            eligible=pid in ab.index
            details.append(dict(level=level,paper_row_id=pid,model_id=runs.loc[pid,'model_id'],
                        eligible=eligible,empty_features='|'.join(a.columns[a.loc[pid]]),
                        notes='已核对预测键、资格及逆变换' if eligible else '冻结资格未通过，保留空值，不以其他层补齐',
                        y_pred_total=ab.loc[pid,'y_pred_total'] if eligible else None))
    p=pd.concat(pieces,ignore_index=True)
    for k in ['matched_both','api_returnable']:
        p['common_'+k]=p.groupby('pair_id')[k].transform('all')
    require(not p.duplicated(['level','pair_id']).any(),'层和配对复合主键重复')
    p['is_rise']=p.k_power>1
    p['is_rise_hat']=p.k_hat>1
    return p, dict(gpu_levels=pd.DataFrame(layers),gpu_parents=pd.DataFrame(details),
                   gpu_runs=run_rows,gpu_excluded=excluded),src.sources


def export(root, filename, d):
    if not isinstance(d,pd.DataFrame):
        d=pd.DataFrame(d)
    for k in d.select_dtypes(include=['number']):
        if k.endswith('_n'):
            d[k]=d[k].astype('Int64')
        require(not np.isinf(d[k].to_numpy(dtype=float,na_value=np.nan)).any(), filename+' '+k)
    p=Path(root)/filename
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_suffix(p.suffix+'.tmp')
    d.to_csv(tmp,index=False,encoding='utf-8-sig',lineterminator='\n',na_rep='')
    os.replace(tmp,p)


def weight(df, mode):
    """Recompute weights after slicing. Every model has mass 1/M in hierarchy mode."""
    if mode=='pair':
        return np.full(len(df),1.0/len(df))
    require(mode=='hierarchy','unknown weight')
    m=df.model_id.nunique()
    g=df.groupby('model_id').scan_group_id.transform('nunique')
    r=df.groupby('scan_group_id').reference_curve_id.transform('nunique')
    n=df.groupby('reference_curve_id').pair_id.transform('size')
    a=1.0/(m*g*r*n).to_numpy()
    require(abs(math.fsum(a)-1.)<1e-12,'不完整的四层权重')
    return a


def q90(values, weights):
    """The smallest observed absolute error reaching 90% mass, including exact boundaries."""
    order=np.argsort(values,kind='stable')
    cum=np.cumsum(weights[order],dtype=np.float64)
    return values[order[np.searchsorted(cum,.9-1e-14,side='left')]]


def sign_rates(weights, actual, predicted):
    up=actual>0
    raised=predicted>0
    hit=up & raised
    false=(~up) & raised
    miss=up & (~raised)
    uncertain=predicted==0
    p=weights[up].sum()
    n=weights[~up].sum()
    return dict(actual_rise_n=up.sum(), predicted_rise_n=raised.sum(), true_rise_n=hit.sum(),
                false_rise_n=false.sum(), missed_rise_n=miss.sum(), uncertain_n=uncertain.sum(),
                rise_recall=weights[hit].sum()/p if p else None,
                false_positive_rate=weights[false].sum()/n if n else None,
                direction_hit_rate=weights[(np.sign(actual)==np.sign(predicted)) & ~uncertain].sum())


def summarize(z,w):
    actual=z.P_point_total_W.to_numpy()
    delta=actual-z.P_ref_total_W.to_numpy()
    comb_abs=np.abs(z.e_comb_W.to_numpy())
    def avg(v):
        return float(np.dot(w,v))
    out={}
    for route,key in ROUTES.items():
        g=z[key].to_numpy()
        est_delta=g-(z.P_ref_total_W if route=='A3' else z.g_ref_hat_W).to_numpy()
        err=g-actual
        a=np.abs(err)
        cuts=delta-est_delta
        out[route]=dict(mae_W=avg(a),bias_W=avg(err),rmse_W=math.sqrt(avg(err**2)),
                       p90_abs_W=q90(a,w),max_abs_W=np.max(a),mape_pct=100*avg(a/actual),
                       cut_mae_W=avg(np.abs(cuts)),cut_bias_W=avg(cuts),
                       mae_gain_to_A2_W=avg(a-comb_abs),
                       A2_win_n=(a>comb_abs).sum(),A2_loss_n=(a<comb_abs).sum(),
                       **sign_rates(w,delta,est_delta))
    e_ref=z.e_ref_W.to_numpy()
    e_ratio=z.e_ratio_W.to_numpy()
    cross=2*e_ref*e_ratio
    left,right,term=avg(e_ref**2),avg(e_ratio**2),avg(cross)
    mse=avg(z.e_comb_W.to_numpy()**2)
    same(mse,left+right+term,'加权均方误差分解')
    budget=dict(mae_ref_term_W=avg(np.abs(e_ref)),mae_ratio_term_W=avg(np.abs(e_ratio)),
                bias_ref_term_W=avg(e_ref),bias_ratio_term_W=avg(e_ratio),
                mse_ref_term_W2=left,mse_ratio_term_W2=right,cross_W2=term,mse_A2_W2=mse,
                cancel_n=(cross<0).sum(),reinforce_n=(cross>0).sum(),zero_n=(cross==0).sum(),
                cancel_share=avg(cross<0),reinforce_share=avg(cross>0),
                cancellation_W=avg(abs(e_ref)+abs(e_ratio)-comb_abs),
                A2_cost_vs_A3_W=out['A2']['mae_W']-out['A3']['mae_W'])
    return out,budget


def dimensions(base):
    yield 'all','all',base
    for col in ['model_id','gpu_model','gpu_count','rho_bin','is_rise','task','repeat_count_changed','api_support_status']:
        for label,sub in base.groupby(col,sort=True):
            yield col,str(label),sub


def metrics(pairs):
    scores=[];decomp=[];tails=[];coverage=[];shift=[]
    for level,base in pairs.groupby('level',sort=False):
        counts=dict(level=level,info_mode='X',formal=False,unit='pair',fixed_arrival_transfer=TRANSFER)
        for mode in ('online_finite','online_timed','offline_batch'):
            z=base if mode=='online_finite' else base.iloc[:0]
            coverage.append(dict(**counts,service_mode=mode,total=len(z),matched=int(z.matched_both.sum()),
                      n_supported=int(z.api_returnable.sum()),config_absent=int(z.api_support_status.eq(
                          'unobserved_reference_configuration').sum()),
                      rho_outside=int(z.api_support_status.eq('outside_observed_rho_range').sum()),
                      rho_sparse=int(z.api_support_status.eq('sparse_rho_neighbourhood').sum()),
                      missing_absolute_n=int((~z.matched_both).sum()),
                      reason='有限请求在线端点；无固定部署外部到达率验证' if len(z) else '无对应模式样本'))
        # Each support intersects the full candidate frame, never hides the rejected 85 pairs.
        masks=dict(offline=base.matched_both,supported=base.api_returnable,
                   common_offline=base.common_matched_both,common_supported=base.common_api_returnable,
                   added_offline=base.matched_both&~base.common_matched_both,
                   added_supported=base.api_returnable&~base.common_api_returnable)
        for support,mask in masks.items():
            for by,label,subset in dimensions(base):
                if by!='all' and support.startswith('added_'):
                    break
                z=subset[mask.loc[subset.index].to_numpy()]
                keys=dict(level=level,support=support,slice_by=by,slice_value=label,
                          n=len(z),total=len(subset),answer_rate=len(z)/len(subset),
                          n_references=z.reference_curve_id.nunique(),n_groups=z.scan_group_id.nunique(),
                          n_models=z.model_id.nunique(),
                          n_runs=len(set(z.ref_paper_row_id)|set(z.point_paper_row_id)))
                for weighting in ['hierarchy','pair']:
                    head=dict(**keys,weighting=weighting)
                    if len(z):
                        result,budget=summarize(z,weight(z,weighting))
                    else:
                        result,budget={r:{} for r in ROUTES},{}
                    scores.extend(dict(**head,route=r,**vals) for r,vals in result.items())
                    if by in ('all','model_id','is_rise'):
                        decomp.append(dict(**head,**budget))
            if support in ('offline','supported'):
                y=base[mask].copy()
                y['abs_error_W']=y.e_comb_W.abs()
                y=y.sort_values(['abs_error_W','pair_id'],ascending=[False,True]).head(5)
                for rank,row in enumerate(y.to_dict('records'),start=1):
                    tails.append(dict(level=level,support=support,rank=rank,**{k:row[k] for k in
                        ('pair_id model_id scan_group_id gpu_model gpu_count rho_request k_power k_hat '
                         'P_point_total_W g_comb_offline_W e_ref_W e_ratio_W e_comb_W abs_error_W '
                         'interaction api_support_status repeat_count_changed').split()}))
    scores=pd.DataFrame(scores)
    top=scores[scores.slice_by=='all'].set_index(['level','support','weighting','route'])
    for level in LEVELS:
        for s in ('offline','supported'):
            for weighting in ('hierarchy','pair'):
                for route in ROUTES:
                    full,common,new=[top.loc[(level,k,weighting,route)] for k in (s,'common_'+s,'added_'+s)]
                    require(full.n==common.n+new.n,'扩展集未精确分区')
                    shift.append(dict(level=level,support=s,weighting=weighting,route=route,
                                      common_n=common.n,added_n=new.n,own_n=full.n,common_mae_W=common.mae_W,
                                      added_mae_W=new.mae_W,own_mae_W=full.mae_W,
                                      shift_W=full.mae_W-common.mae_W))
    return dict(gpu_metrics=scores,gpu_decomposition=pd.DataFrame(decomp),gpu_tail=pd.DataFrame(tails),
                gpu_coverage=pd.DataFrame(coverage),gpu_shift=pd.DataFrame(shift))


def matched(base):
    """Contrast every level with L1 at identical keys before changing coverage."""
    l1=index(base[base.level=='L1'],'pair_id')
    for level in LEVELS:
        m=index(base[base.level==level],'pair_id')
        require(l1.index.equals(m.index),'L1 参照键')
        for tag,field in [('offline','matched_both'),('supported','api_returnable')]:
            included=m[m[field]]
            require(l1.loc[included.index,field].all(),'支持非嵌套')
            ref=l1[l1[field]]
            common=ref.loc[included.index]
            require((included.reference_curve_id==common.reference_curve_id).all(),'比较权重组错位')
            for weighting in ['hierarchy','pair']:
                v=weight(ref,weighting)
                u=weight(common,weighting)
                full=np.dot(v,ref.e_comb_W.abs())
                fixed=np.dot(u,common.e_comb_W.abs())
                current=np.dot(u,included.e_comb_W.abs())
                yield dict(level=level,support=tag,weighting=weighting,full_L1_n=len(ref),
                           n=len(common),n_models=common.model_id.nunique(),
                           L1_full_W=full,L1_identical_W=fixed,own_mae_W=current,
                           support_change_W=fixed-full,model_change_W=current-fixed,net_change_W=current-full)


def findings(out, tabs):
    table=tabs['gpu_metrics']
    base=table[(table.weighting=='hierarchy') & (table.slice_by=='all')]
    t=base.set_index(['level','support','route'])
    z=tabs['gpu_decomposition']
    z=z[(z.weighting=='hierarchy') & (z.slice_by=='all') & (z.support=='supported') & (z.level=='L1')].iloc[0]
    f=tabs['gpu_matched']; f=f[(f.support=='supported') & (f.weighting=='hierarchy')]
    x=t.loc[('L1','supported','A2')]
    u=t.loc[('L1','offline','A2')]
    tail=tabs['gpu_tail']
    tail=tail[(tail.level=='L1') & (tail.support=='supported')]
    v=tail.iloc[0]
    text=['# 历史 GPU 组合核对','',
          '限定于既有历史确认运行。各层并列，L1 为预先指定的完整覆盖示例。下表单位 W，采用逐级等权。离线含超出相对接口支持的历史预测，不能据此要求新部署返回数值。','',
          '|层|范围|配对/415|模型|A0|A1|A2|A3|A4|B1 × 预测锚点|',
          '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for h in LEVELS:
        for k in ['offline','supported','common_supported']:
            y=t.loc[(h,k,'A2')]
            text.append('|'+h+'|'+k+f'|{y.n:.0f}|{y.n_models:.0f}|'+
                        '|'.join(f"{t.loc[(h,k,r),'mae_W']:.2f}" for r in ROUTES)+'|')
    text+=['','## 完整覆盖与误差来源','',
           f'固定 L1。离线 A2 的 MAE 为 {u.mae_W:.2f} W，邻域子集为 {x.mae_W:.2f} W，'
           f'邻域 MAPE 为 {x.mape_pct:.2f}%，偏差 {x.bias_W:+.2f} W，绝差 P90 为 {x.p90_abs_W:.2f} W。'
           f'邻域内把实测锚点改为预测锚点时，MAE 改变 {z.A2_cost_vs_A3_W:+.2f} W。'
           f'锚点误差项 MAE {z.mae_ref_term_W:.2f} W，比值项 {z.mae_ratio_term_W:.2f} W。'
           f'逐对同向 {z.reinforce_n:.0f}，反向 {z.cancel_n:.0f}，反向抵消使加权绝差比两项绝差之和小 {z.cancellation_W:.2f} W。'
           f'两项均方与交叉项之和为 {z.mse_ref_term_W2:.2f} + {z.mse_ratio_term_W2:.2f} + ({z.cross_W2:.2f}) = {z.mse_A2_W2:.2f} W²，使用未取整数核对。','',
           f'邻域内最大绝差案例 {v.pair_id}，锚点项 {v.e_ref_W:+.2f} W，比值项 {v.e_ratio_W:+.2f} W，'
           f'合计 {v.e_comb_W:+.2f} W。前 5 个大绝差涉及 {tail.pair_id.str.split("_").str[1].nunique()} 个目标运行，切勿将共享运行当作独立样本。'
           f'实测 k>1 共 {x.actual_rise_n:.0f} 对，识别 {x.true_rise_n:.0f}，漏 {x.missed_rise_n:.0f}，误报 {x.false_rise_n:.0f}。'
           '预测功率回升的判断基于各自路线的预测目标减其对应参考值（A3 用实测参考）。A0 的平值另列为不判方向。','',
           '## 同一组键上与 L1 比较','',
           '下表只取 B3 邻域。支持变化项在固定 L1 下从原 330 对转至对应层支持，模型变化项仅替换模型并固定该层的支持。两项均为 MAE 之差，负值表示均值降低。不以任何一种分母重新挑选模型。','',
           '|层|配对|L1 原范围 W|L1 同支持 W|本层同支持 W|支持变化 W|模型变化 W|',
           '|---|---:|---:|---:|---:|---:|---:|']
    for y in f.itertuples():
        text.append(f'|{y.level}|{y.n}|{y.L1_full_W:.2f}|{y.L1_identical_W:.2f}|{y.own_mae_W:.2f}|{y.support_change_W:+.2f}|{y.model_change_W:+.2f}|')
    text+=['','## 证据限制和复核索引','',
           '只读冻结预测。gpu_runs.csv 对照 116 次历史确认，gpu_parents.csv 覆盖六层各 116 次原运行，gpu_levels.csv 记录冻结回执及特征集合。'
           '按原始十字段运行键及模型级隔离重检。九字段扫描组沿用原定义，并在组内检查数据变体、元数据、部署与已知版本等 14 个字段的非空一致性。'
           '静态部署记录不能证明所有运行时设置或物理卡组完全一致。G-perGPU 的冻结输出已完成还原，计算只用 y_pred_total，禁止再乘卡数。L0 和 L0A 不含并发档位，A4 与 A0 对应输出相同。','',
           '544 条确认记录中，116 条自锚点不当样本，13 条并发较低而请求率不降的记录留在 gpu_excluded.csv。'
           '其余 415 对包括 203 对重复次数不同；这可能改变总请求、稳态时长及实际输出，另列 repeat_count_changed 切片。'
           '在线有限请求以 openai-chat、固定请求数和无速率上限设置识别，Q 按稳态输出词元率除以全程平均输出长度复算。'
           '全程完成数和实际平均批量可查，外部计划到达、同窗接纳、排队及在途留空。没有独立的定时到达或离线批量样本。'
           '历史 ρ 取自结果，A2 不输入实测参考或目标功率，也不构成固定部署到达率迁移验证。','',
           'gpu_metrics.csv 同时给出逐对等权与逐级等权。逐级口径在每个切片内按模型、组、参考、点分配相同的同级权重。'
           'P90 取绝差累积加权质量达到 90% 的第一观测值。零基数的率留空。方向命中只计同号且不含零；预测零列入不确定。'
           'A2 的 B3 与 B1 对照固定相同键，B1 只作历史敏感性，不在超支持时接替。'
           'rho_bin 按左开右闭分段。gpu_shift.csv 给出六层公共支持与各层扩大后的结果，gpu_matched.csv 给出逐层和 L1 的同支持比较。'
           'gpu_tail.csv 每层每种主要支持取绝差前五。所有绝差指标按 GPU 组总 W 计，均非整机成绩。']
    p=out/'audit/gpu_findings.md'
    p.write_text('\n'.join(text)+'\n',encoding='utf8',newline='\n')


def dictionary(tabs):
    spec={}
    def reg(keys,unit,meaning):
        for key in keys.split():
            require(key not in spec,'重复字典 '+key)
            spec[key]=(unit,meaning)
    reg('level','类别','Step8 冻结绝对候选层级')
    reg('info_mode kind formal','标记','X 历史组合；不授予事前或同机正式资格')
    reg('unit','单位','分母计量单位为非自配对')
    reg('fixed_arrival_transfer','状态','未验证固定部署改变外部到达率的迁移')
    reg('service_mode','类别','在线有限供给、在线定时与离线批量分开')
    reg('total','对','该层原始配对框架中该切片的总数')
    reg('matched n_both','对','两父均能在该层找到 A 模型绝对输出')
    reg('n_supported','对','两父绝对输出可得且 B3 为邻域可返回')
    reg('config_absent rho_outside rho_sparse','对','B3 参考配置缺失、ρ 越界、邻域稀疏各自计数，独立于绝对层缺失')
    reg('missing_absolute_n','对','本层未同时找到两父冻结输出的配对数')
    reg('reason missing_absolute notes missing_runtime','说明','上游排除、缺项、核对结果或证据边界')
    reg('support','类别','offline 双端，supported 再限 B3 邻域；common_ 六层交集，added_ 本层去掉交集')
    reg('slice_by slice_value','类别','分组变量及其取值，all 指不分层切片')
    reg('n','对','同支持实际评分配对数')
    reg('answer_rate','比例','n/total，离线或子集覆盖不等同外部接口可用率')
    reg('n_references','条','有效参考曲线去重数')
    reg('n_groups','组','扫描组去重数')
    reg('n_models','个','模型身份去重数')
    reg('n_runs n_rows','次','相应口径原运行键去重数')
    reg('weighting','类别','hierarchy 为模型→组→参考曲线→点逐级等权；pair 为逐对等权')
    reg('mae_ref_term_W mae_ratio_term_W','W','A2 锚点、响应项各自的绝差加权均值')
    reg('bias_ref_term_W bias_ratio_term_W','W','A2 锚点、响应项各自的有符号加权均值')
    reg('mse_ref_term_W2 mse_ratio_term_W2','W²','A2 两项各自的加权均方')
    reg('sq_ref_W2 sq_ratio_W2','W²','锚点项、响应项分别平方')
    reg('cross_W2','W²','2×e_ref_W×e_ratio_W；汇总表取加权均值')
    reg('mse_A2_W2','W²','A2 误差加权均方，两均方项与交叉项之和')
    reg('cancel_n reinforce_n zero_n','对','两项乘积负、正、零的原始配对数')
    reg('cancel_share reinforce_share','比例','反向抵消、同向放大的加权质量')
    reg('cancellation_W','W','两项绝差之和减组合绝差的加权均值')
    reg('A2_cost_vs_A3_W','W','相同配对 A2 MAE 减 A3 MAE')
    reg('pair_id','键','原参考运行与目标运行构成的有向唯一配对')
    reg('paper_row_id ref_paper_row_id point_paper_row_id','键','冻结运行身份；ref 为参考，point 为目标')
    reg('scan_group_id','键','模型、卡型、卡数、精度、TP、DP、EP、任务、种子九字段分组')
    reg('C C_point C_ref','条','运行或相应端点的部署并发上限，非 CPU 功率')
    reg('Q_point Q_ref Q_est_req_s','请求/s','稳态输出词元速率/全程平均输出长度，非外部到达率')
    reg('algorithm target_strategy fit_id','标记','绝对候选算法、训练目标与最终拟合身份')
    reg('prediction_sha256','摘要','冻结绝对预测 Parquet 的 SHA-256')
    reg('n_features features','特征','冻结合同定义的特征总数与名称，名称用 | 分隔')
    reg('route','类别','A0 恒值、A1 比例、A2 预测锚点、A3 实测锚点、A4 目标直接预测、B1_ridge 比值简化')
    reg('mae_W abs_error_W','W','加权平均绝差；逐对表为绝对误差')
    reg('bias_W','W','预测减实测的加权均值')
    reg('rmse_W','W','加权平均平方误差开根')
    reg('p90_abs_W','W','按绝差递增，首次达到累计 90% 权重的值')
    reg('max_abs_W','W','支持集合内最大绝差')
    reg('mape_pct','%','逐对绝差除以正的实测目标功率，再加权并乘 100')
    reg('cut_mae_W cut_bias_W','W','参考减目标的削减绝差均值与偏差；A3 采用实测参考')
    reg('mae_gain_to_A2_W','W','本路线 MAE 减 A2 MAE，正值为采用 A2 的收益')
    reg('A2_win_n A2_loss_n','对','A2 绝差严格更小、严格更大的配对计数')
    reg('actual_rise_n predicted_rise_n','对','实测、对应估计各自目标高于参考的配对数')
    reg('true_rise_n false_rise_n missed_rise_n','对','正确预报回升、误报回升、漏报回升数')
    reg('uncertain_n','对','预测目标等于其参考，方向不明确的配对数')
    reg('rise_recall false_positive_rate','比例','正确回升占实际回升、误报占实际未回升的加权质量比')
    reg('direction_hit_rate','比例','预测和实测变化严格同号的加权占比，触零不计命中')
    reg('model_id diag_model_id','身份','原模型及诊断模型的精确名称')
    reg('reference_curve_id','键','共享同一次参考运行的曲线')
    reg('api_support_status','类别','冻结 B3 相对接口在该历史键上的邻域结论')
    reg('rho_request','比例','目标实测估计请求率 Q 除以参考 Q')
    reg('k_hat k_B1 k_power','比例','B3 预测比、B1 简化预测比、实测目标与参考的组功率比')
    reg('P_ref_total_W P_point_total_W P_total_W','W','指定端点稳态 GPU 总能量除以稳态时长')
    reg('g_ref_hat_W g_point_hat_W y_pred_total','W','绝对候选冻结的组总功率，不再乘卡数')
    reg('g_comb_offline_W g_comb_supported_W','W','预测参考组 W × B3 比值，后一列另要求该历史键在 B3 邻域')
    reg('g_cond_W','W','实测参考 W × B3 比值，仅 A3 对照')
    reg('e_ref_W','W','B3 比值×(预测参考−实测参考)')
    reg('e_ratio_W','W','实测参考×(B3 比值−实测比值)')
    reg('e_comb_W','W','A2 离线目标估计减实测目标')
    reg('g_const_W g_linear_W g_B1_W','W','预测参考分别乘 1、ρ 和 B1 比值')
    reg('run_key ref_run_key point_run_key','键','原运行十字段 JSON 键')
    reg('gpu_model task weight_precision','类别','原 GPU 型号、文本任务、权重精度')
    reg('gpu_count num_gpus','卡','实测 GPU 组卡数，不证明全机覆盖')
    reg('ref_repeats point_repeats num_request_repeats','次','参考、目标或原运行的基础请求序列重复次数')
    reg('repeat_count_changed comparison_quality','标记','两端重复次数改变及可比条件说明')
    reg('rho_bin','区间','ρ 分箱，左开右闭')
    reg('matched_both api_returnable common_matched_both common_api_returnable','布尔','双端可连、再限邻域；common_ 要求六层全满足')
    reg('cut_measured_W cut_A2_W cut_error_W','W','实测或 A2 预测的参考减目标，误差为预测减实测')
    reg('interaction','类别','两误差项符号相反 cancel、相同 reinforce 或含零 zero')
    reg('Q_origin','类别','历史 Q 来源为吞吐量估计')
    reg('plan_req_s accepted_req_s ref_plan_req_s point_plan_req_s ref_accepted_req_s point_accepted_req_s','请求/s','计划到达率与同窗接纳率，缺证不代填')
    reg('in_flight queued ref_in_flight point_in_flight ref_queued point_queued','请求','在途与排队，原表无同窗证据')
    reg('completed_requests ref_completed_requests point_completed_requests','请求','原运行全程完成数，非稳态完成数')
    reg('avg_batch_size ref_avg_batch_size point_avg_batch_size','条','官方运行序列平均批量')
    reg('is_rise is_rise_hat','布尔','实测 k 或 B3 比值大于 1')
    reg('eligible empty_features','资格','冻结资格位及该行缺失特征名，资格由上游合同判定')
    reg('split','类别','历史确认划分')
    reg('tensor_parallel data_parallel expert_parallel','数量','张量、数据及专家并行配置')
    reg('seed','整数','上游运行种子')
    reg('path_workload_variant meta_endpoint_type meta_burstiness','配置','原工作负载变体、端点类型及请求突发性参数')
    reg('meta_request_rate','配置','原请求速率设置为不设上限，非有限计划率')
    reg('meta_max_concurrency','条','客户端最大并发声明')
    reg('meta_max_output_tokens meta_max_num_batched_tokens','词元','输出和批量词元上限声明')
    reg('deployment_recipe_sha256 prov_planned_prompt_template_sha256 prov_planned_base_input_lengths_sha256 prov_planned_request_list_sha256','摘要','静态部署、模板、基础输入长度向量或请求列表的 SHA-256')
    reg('prov_config_revision prov_planned_dataset_revision prov_planned_tokenizer_revision','版本','配置、计划数据集及分词器版本')
    reg('meta_num_prompts','条','基础请求数乘重复次数')
    reg('steady_state_energy_joules','J','稳态窗口全部 GPU 能量')
    reg('steady_state_duration_seconds meta_duration','s','稳态窗口时长、全程元数据时长分别保留')
    reg('energy_per_token_joules','J/词元','稳态 GPU 能耗除以产出词元数')
    reg('total_output_tokens','词元','全程实际输出词元数')
    reg('avg_output_len','词元/请求','全程输出词元数/完成请求数')
    reg('meta_request_throughput','请求/s','原运行元数据全程吞吐，不代替 Q')
    reg('prov_config_status prov_tokenization_status prov_effective_status','状态','配置、分词及生效工作量证据的上游状态')
    reg('fill_ratio','比例','平均批量除以并发上限')
    reg('Q_tok_s','词元/s','稳态 GPU 能量除以每词元能耗和稳态秒数')
    reg('common_n added_n own_n full_L1_n','对','六层公共、扩大新增、本层及 L1 完整相应范围的配对数')
    reg('common_mae_W added_mae_W own_mae_W','W','公共支持、扩大新增及本层范围上分别重置权重的 MAE')
    reg('shift_W','W','本层自身范围 MAE 减公共支持 MAE')
    reg('L1_full_W L1_identical_W','W','L1 对应范围及限制到被比较层后各自的 MAE')
    reg('support_change_W model_change_W net_change_W','W','从 L1 开始依次限制支持、替换模型的 MAE 变化及总变化')
    reg('rank','序位','层及范围内 A2 绝差降序前五，平值按键排序')
    for field in sorted({f for df in tabs.values() for f in df.columns}):
        unit,meaning=spec[field]
        yield dict(field=field,unit=unit,calculation=meaning,missing='无证据、支持不足或该项分母为零，禁止补零',
                   use='历史 GPU 核验，见 '+','.join(k for k,v in tabs.items()if field in v))


def build(out):
    if not __debug__:
        raise RuntimeError('必须启用断言')
    out=Path(out)
    p,more,src=prepare()
    tables={'gpu_pairs':p,**more,**metrics(p),'gpu_matched':pd.DataFrame(matched(p))}
    d=list(dictionary(tables))
    for name,df in tables.items():
        export(out,'results/'+name+'.csv',df)
    export(out,'audit/gpu_sources.csv',src)
    export(out,'audit/gpu_dictionary.csv',d)
    findings(out,tables)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    build(args.output)

