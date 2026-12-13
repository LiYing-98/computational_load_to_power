"""Publish the four review copies. Verify exported cells numerically with the saved OOXML."""
from pathlib import Path
import sys
import json
import os
import math
import subprocess
import zipfile
import xml.etree.ElementTree as ET
import pandas as pd
import numpy as np
from PIL import Image, ImageOps
from history import ROOT, REP, save, read, sha

RUNTIME = Path(os.environ.get('CODEX_RUNTIME_ROOT',Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'))
TOOLS = (Path(os.environ['SPREADSHEET_TOOLS']) if 'SPREADSHEET_TOOLS' in os.environ else
         max((Path.home()/'.codex/plugins/cache/openai-primary-runtime/spreadsheets').glob('*/skills/spreadsheets/container_tools')))
TMP=ROOT/'.runtime'/'workbooks'
A='01_data'
B='02_cpu_contribution'
C='03_cpu_gpu_association'
D='05_evaluation'
ML='官方稳定 H100，274 次 / 22 模型。development 为 218 次，confirmatory 为 56 次'
MAP='开发集外折 218 次 / 17 模型，历史留出 56 次 / 5 模型。δ 分母为代理与 GPU 之和'
N='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def column(number):
    s=''
    while number:
        number,i=divmod(number-1,26)
        s=chr(65+i)+s
    return s


def table(folder,file,name,title,first='',note=ML,where=None):
    path=ROOT/folder/file
    df=pd.read_parquet(path) if path.suffix=='.parquet' else pd.read_csv(path,float_precision='round_trip',keep_default_na=False,na_values=[''])
    if where:
        df=df.query(where)
    cols=first.split()
    df=df[cols+[c for c in df if c not in cols]]
    formats=[]
    for k, series in df.items():
        if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
            formats.append('')
        elif k in ('proxy_to_gpu','proxy_share','fraction','threshold','ape','mape','mdape','cv','delta') or k.startswith(('delta_mean','delta_p','delta_median')) or k.endswith(('_coverage','_fraction','_relative_range','_cv')) or k=='coverage':
            formats.append('0.00%')
        elif pd.api.types.is_integer_dtype(series):
            formats.append('0')
        else:
            formats.append('#,##0.0000' if k!='slope' else '0.000000')
    rows=df.astype(object).where(df.notna(),None).values.tolist()
    return dict(name=name,title=title,note=note,source=folder+'/'+file,header=list(df),rows=rows,formats=formats)


def sheets(folder):
    if folder==A:
        return 'paired_run_master',[
            table(A,'coverage_summary.csv','覆盖统计','测量覆盖与稳定资格','cohort dimension category n_runs n_models n_scan_groups n_cpu n_main_proxy n_verified', '全部文本 694 次，缺失保留空值。n_verified 指有直接证据的完整 CPU 标签数'),
            table(A,'paired_run_master.parquet','运行账本','每次运行的设备读数与身份','run_id paper_row_id model_id gpu_model num_gpus task max_num_seqs P_GPU_W P_proxy_W proxy_to_gpu proxy_share split eligible_proxy exclusion_reason scan_group_id', '694 行，J 为焦耳，W 为瓦，时间以秒计。绝对起止时间未保留'),
            table(A,'zone_evidence_matrix.csv','计量证据','索引与物理计量域','evidence_id domain scope decision evidence limit','区 0 与 2 仅作代理，区 1 和 DRAM 单列'),
            table(A,'paired_run_master.parquet','主集成员','代理分支的冻结支持域','run_id model_id split fold scan_group_id num_gpus max_num_seqs P_proxy_W P_GPU_W',where='eligible_proxy'),
            table(A,'scan_group_membership.csv','扫描分组','并发点、重复策略与分区','run_id scan_group_id model_id split is_stable max_num_seqs num_request_repeats','全部 694 次，72 组。重复并发点保留独立身份'),
            table(A,'exclusions.csv','排除明细','主集以外的记录','run_id gpu_model model_id quality_reason exclusion_reason supplemental_proxy','缺测与非稳定分列，补充集不参与拟合'),
            table(A,'field_dictionary.csv','字段释义','运行账本字段、单位与来源','','同名字段与机器可读主表逐一对应')]
    if folder==B:
        fields='split weighting metric unit n_runs n_models median p10 p90 mean sd min max'
        return 'contribution_results',[
            table(B,'distribution_summary.csv','总体分布','稳定窗口的功率与比例',fields),
            table(B,'subgroup_summary.csv','分组分布','部署、任务与工况分组','dimension category '+fields),
            table(B,'scan_group_variation.csv','扫描组变化','跨运行变异与并发端点','scan_group_id model_id num_gpus n_C proxy_range_W proxy_relative_range proxy_cv gpu_range_W'),
            table(B,'variance_decomposition.csv','变异分解','按运行加权的平方和分解','split metric n_runs between_fraction within_fraction'),
            table(B,'repetition_sensitivity.csv','重复敏感性','重复配置及重复策略的敏感性'),
            table(B,'supplemental_summary.csv','补充样本','非稳定与全程窗口的隔离描述','window cohort unstable_reason weighting metric unit n_runs n_models median','按窗口与原始稳定原因分列，仅作描述'),
            table(C,'metric_definitions.csv','指标定义','分布、比例与关联的解释')]
    if folder==C:
        fields='split dimension category level predictor n_runs n_models n_scan_groups pearson spearman slope reason'
        return 'association_results',[
            table(C,'global_and_stratified_association.csv','总体与分层','实测 GPU 与代理功率的关系',fields),
            table(C,'within_between_association.csv','组间与组内','同一支持域的组间均值和组内中心化',fields,'主要证据要求至少四个不同 C 和有效 GPU 跨度。空值原因见 reason'),
            table(C,'per_scan_group_association.csv','逐扫描组','每组方向、相关与可辨识性','scan_group_id model_id tier n_C num_gpus pearson spearman slope reason'),
            table(C,'scan_points.csv','实测点','逐运行功率及组内偏离量'),
            table(C,'sensitivity_summary.csv','敏感性','重复策略与资格门槛'),
            table(C,'model_cluster_bootstrap.csv','簇抽样区间','以具体模型为簇的描述性区间','split level metric n_models estimate p025 p975 status'),
            table(C,'metric_definitions.csv','指标定义','可辨识规则及统计口径')]
    review='split candidate weighting n_runs n_models mae_W bias_W rmse_W delta_mean delta_p95 coverage in_range_coverage'
    cases='run_id candidate split model_id num_gpus max_num_seqs P_GPU_W P_proxy_W prediction_W error_W delta support_status'
    return 'prediction_results',[
        table(D,'metrics.csv','候选比较','六项代理映射的同支持域对照',review,MAP),
        table(D,'scored_predictions.parquet','逐运行预测','外折与历史留出预测',cases,MAP),
        table(D,'per_model_metrics.csv','逐模型误差','按模型隔离的误差','model_id '+review,MAP),
        table(D,'paired_contrasts.csv','配对差值','前者减参照的绝对误差差值','','同次运行作差，负值有利于前者。历史留出 5 个模型不估区间'),
        table(D,'per_model_contrasts.csv','逐模型差值','固定模型内逐运行作差','',MAP),
        table(D,'strict_metrics.csv','量程内对照','同卡数训练量程内的共同支持域',review,'开发集 192 次，历史留出 52 次。使用同一冻结预测'),
        table(D,'error_contribution_thresholds.csv','阈值覆盖','代理合计误差贡献的敏感性阈值','split candidate weighting threshold fraction n_pass n_runs n_models','fraction 按所选权重汇总，n_pass 是实际行数'),
        table(D,'slice_metrics.csv','配置切片','任务、卡数、并发与功率区间','dimension level '+review,MAP),
        table(D,'support_diagnostics.csv','适用范围','量程、覆盖与外推标记','',MAP),
        table(D,'failure_cases.csv','失败案例','高贡献与极端误差','reason '+cases,MAP)]


def verify(path, specs):
    values=0
    with zipfile.ZipFile(path) as z:
        names=[e.get('name') for e in ET.fromstring(z.read('xl/workbook.xml')).findall('.//'+N+'sheet')]
        assert names==[s['name'] for s in specs]
        strings=[''.join(v.itertext()) for v in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in z.namelist() else []
        for i,s in enumerate(specs,1):
            sheet=ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml'))
            assert sheet.find('.//'+N+'pane').get('topLeftCell')=='C6'
            assert ET.fromstring(z.read(f'xl/tables/table{i}.xml')).find(N+'autoFilter') is not None
            cells={v.get('r'):v for v in sheet.iter(N+'c')}
            assert all(v.get('t')!='e' for v in cells.values())
            for rownum,row in enumerate([s['header']]+s['rows'],5):
                for j,v in enumerate(row,2):
                    key=column(j)+str(rownum)
                    cell=cells.get(key)
                    raw=None if cell is None else cell.findtext(N+'v')
                    if v is None or v=='':
                        assert raw in (None,''), (key,raw)
                        continue
                    if cell.get('t')=='inlineStr':
                        actual=''.join(cell.find(N+'is').itertext())
                    elif cell.get('t')=='s':
                        actual=strings[int(raw)]
                    elif cell.get('t')=='b':
                        actual=raw=='1'
                    else:
                        actual=raw
                    if isinstance(v,(float,int)) and not isinstance(v,bool):
                        assert math.isclose(float(actual),v,rel_tol=1e-12,abs_tol=1e-12),(s['name'],key,v,actual)
                    else:
                        assert actual==v,(s['name'],key,v,actual)
                    values+=1
    return dict(file=path.relative_to(ROOT).as_posix(),sha256=sha(path),checked_values=values,
                sheets={s['name']:len(s['rows']) for s in specs},frozen='C6',filters=True)


def publish(folder):
    name,tabs=sheets(folder)
    preview=TMP/name
    preview.mkdir(parents=True,exist_ok=True)
    plan=TMP/(name+'.json')
    target=ROOT/folder/(name+'.xlsx')
    save(plan,dict(output=str(target),preview=str(preview),sheets=tabs))
    if not (os.environ.get('RECHECK_XLSX') == '1' and target.exists()):
        result=subprocess.run([RUNTIME/'node/bin/node.exe','--max-old-space-size=6000',ROOT/'scripts/workbooks.mjs',RUNTIME,plan])
        if result.returncode == 3221226505:
            # A Windows native renderer can fail during teardown after the saved file is closed.
            # Accept this one case only after comparing the exported data cell by cell.
            verify(target,tabs)
        else:
            result.check_returncode()
    options=['--middle']
    checks=[]
    for t in tabs:
        sheet=t['name']
        options.extend(['--print-support',sheet])
        checks.extend(['--gutter',sheet+'!A','--title',sheet+'!B2:'+column(len(t['header'])+1)+'2'])
    for tool,args in [('set_default_font',options),('check_formulas',[]),('check_style',options+checks)]:
        utility=TOOLS/(tool+'.py')
        command=[RUNTIME/'python/python.exe','-B','-X','utf8']
        if os.name=='nt' and tool=='set_default_font':
            # The bundled formatter uses the POSIX-only fchmod to copy Unix mode bits.
            command+=['-c', "import os,runpy,sys; sys.argv.pop(0); sys.path.insert(0,os.path.dirname(sys.argv[0])); os.fchmod=lambda fd,mode:None; runpy.run_path(sys.argv[0],run_name='__main__')"]
        result=subprocess.run([*command,utility,target,*args],capture_output=True,text=True,encoding='utf8')
        (preview/(tool+'.txt')).write_text(result.stdout+result.stderr,encoding='utf8')
        if result.returncode:
            print((result.stdout+result.stderr)[-1250:])
            result.check_returncode()
    receipt=verify(target,tabs)
    print(receipt,flush=True)
    save(REP/(name+'_verification.json'),receipt)
    tiles=[]
    for f in sorted(preview.glob('*.png')):
        im=Image.open(f).convert('RGB')
        tiles.append(ImageOps.contain(im,(900,190)))
    board=Image.new('RGB',(900, sum(im.height+8 for im in tiles)), '#dbe4e8')
    top=0
    for im in tiles:
        board.paste(im,(0,top))
        top+=im.height+8
    board.save(TMP/(name+'_review.png'))


if __name__=='__main__':
    for d in sys.argv[1:] or [A,B,C,D]:
        publish(d)
