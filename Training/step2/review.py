"""Offline verification of the public Training/step2 directory. Python 3.9+."""
import csv, hashlib, json, math, sys
from pathlib import Path
from collections import Counter,defaultdict
from itertools import zip_longest
from science_checks import check as science,require
ROOT=Path(__file__).resolve().parent
def read(f):
    with (ROOT/f).open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp,strict=True))
def index(f,key):
    rows=read(f)
    a={r[key]:r for r in rows}
    require(len(a)==len(rows) and '' not in a, f+' 主键重复或缺失')
    return a
def split_check(f,parts):
    n=0
    with (ROOT/f).open(encoding='utf-8-sig',newline='') as fp:
        rows=csv.reader(fp,strict=True)
        hdr=next(rows)
        for part in parts:
            require(n+1==int(part['first']),f+' 起点')
            with (ROOT/part['file']).open(encoding='utf-8-sig',newline='') as piece:
                rd=csv.reader(piece,strict=True)
                require(next(rd)==hdr,f+' 表头')
                start=n
                for row in rd:
                    require(row==next(rows,None) and len(row)==len(hdr),f+' 内容')
                    n+=1
                require(n==int(part['last']) and (n-start)==int(part['rows']),f+' 范围')
        require(next(rows,None) is None,f+' 有遗漏')
    return n
def review():
    files=index('PUBLIC_MANIFEST.csv','path')
    for f,r in files.items():
        p=(ROOT/f).resolve()
        require(p.is_relative_to(ROOT) and p.is_file(),f)
        b=p.read_bytes()
        require(len(b)==int(r['bytes']) and hashlib.sha256(b).hexdigest()==r['sha256'],f+' 公开哈希')
    scope=index('PUBLIC_SCOPE.csv','path')
    sealed=index('reproducibility/outputs.csv','path')
    require(len(scope)==239 and len(sealed)==236,'原始交付范围')
    require(set(scope)==set(sealed)|{'reproducibility/'+k for k in ('outputs.csv','verify.log','final.json')},'登记遗漏')
    for f,r in scope.items():
        if f in sealed:require(sealed[f]['sha256']==r['local_sha256'],f+' 本地摘要')
        if r['status']=='local_detail':
            require(f not in files and not r['public_sha256'],f)
        else:
            require(files[f]['sha256']==r['public_sha256'] and r['local_sha256']==files[f]['local_sha256'],f)
            require((r['status']=='original')==(r['local_sha256']==r['public_sha256']),f+' 版本')
    slices=defaultdict(list)
    for p in read('web/parts.csv'):
        require(files[p['file']]['change']=='part',p['file'])
        slices[p['table']].append(p)
    require({f for f,r in files.items() if r['change']=='part'}=={x['file'] for v in slices.values() for x in v},'分片缺失')
    require(set(slices)=={f for f,r in files.items() if f.endswith('.csv') and int(r['bytes'])>=450000},'表覆盖')
    n=sum(split_check(f,v) for f,v in slices.items())
    runs=index('data/runs.csv','run_id')
    windows=index('data/windows.csv','window_id')
    channels=index('data/channels.csv','channel_id')
    require((len(runs),len(windows),len(channels))==(803,4171,3105),'主表计数')
    for f,key in [('data/hardware.csv','hardware_id'),('data/events.csv','event_id'),('data/work.csv','work_id')]:
        for r in index(f,key).values():
            require(r['run_id'] in runs or (not r['run_id'] and key=='hardware_id'),f+' 作业关联')
    for i,r in windows.items():
        require(r['run_id'] in runs and channels[r['channel_id']]['run_id']==r['run_id'],i+' 窗口关联')
    for r in read('results/time_energy.csv'):
        require(windows[r['window_id']]['run_id']==r['run_id'],'电量关联')
    components=read('results/components.csv')
    require(len(components)==2245 and all(x['run_id'] in runs and not (x['B_W'] or x['R_W']) for x in components),'B 或 R 缺测口径')
    figures=index('figures/index.csv','figure_id')
    require(len(figures)==7 and all(x[k] in files for x in figures.values() for k in ('output_path','source_table','vector','redraw_script')),'图表')
    acceptance=index('audit/acceptance.csv','check_id')
    require(Counter(r['status'] for r in acceptance.values())=={'PASS':30,'BLOCKED':2} and
        {i for i,r in acceptance.items() if r['status']=='BLOCKED'}=={'H02','H03'},'验收状态')
    replay=index('reproducibility/rebuild.csv','path')
    require(len(replay)==181 and all(r['baseline']==r['replayed']==sealed[k]['sha256'] for k,r in replay.items()),'原研究重建回执')
    start=index('audit/upstream_start.csv','path'); end=index('reproducibility/upstream.csv','path')
    require(len(end)==3941 and start.keys()==end.keys() and all(r['unchanged']=='True' and start[k]['sha256']==r['before']==r['sha256'] and start[k]['bytes']==r['bytes'] for k,r in end.items()),'上游记录')
    x04=index('survey/x04_runs.csv','run_id')
    q=index('extension/quality.csv','run_id')
    require(set(q)==set(x04) and Counter(r['quality'] for r in q.values())=={'PASS_MAIN':122,'PASS_LIMITED':129},'展示分层')
    pairs=read('figures/FIG07.csv')
    require(len(pairs)==90,'图7')
    for r in pairs:
        a,b=r['left'],r['right']
        require(q[a]['quality']==q[b]['quality']=='PASS_MAIN' and abs(float(x04[b]['mean_W'])-float(x04[a]['mean_W'])-float(r['delta_W']))<1e-5,'配对复算')
    neg=[r for r in pairs if r['method0']=='full' and float(r['delta_W'])<0]
    require(len(neg)==8 and len({x['left'] for x in neg})==4 and all(r['gpu_type']=='H200' and r['save']=='Not reported' for r in neg),'缺失分层')
    x09=index('survey/x09_runs.csv','run_id')
    require(len(x09)==72 and sum(x['status']=='ok' for x in x09.values())==68,'X09 有效窗')
    require(sum(int(x['bins']) for x in read('web/s15b_seconds_summary.csv'))==6603 and len(read('boards/seconds.csv'))==16740,'秒级范围')
    require(all(not x['job_text_hash'] and not x['sha256'] for x in read('survey/mit_windows.csv')),'受限指纹')
    result=science(ROOT)
    return dict(status='PASS',files_including_manifest=len(files)+1,source_inventory=len(scope),local_detail_only=sum(r['status']=='local_detail' for r in scope.values()),
        tables_with_parts=len(slices),parts=sum(map(len,slices.values())),records_in_parts=n,runs=len(runs),windows=len(windows),figures=len(figures),
        acceptance={'PASS':30,'BLOCKED':['H02','H03']},historical_replay_receipts=len(replay),x04_pairs=len(pairs),x04_negative_full_pairs=len(neg),
        LoRA_delta_per_node_W=result['LoRA']['delta_per_node_W'],matched_minutes=result['matched']['matched_bins_60s'],matched_quarters=result['matched']['matched_bins_900s'],
        scope='仅公开表与原阶段回执。未复跑原始采集，未验证预测性能。')
if __name__=='__main__':
    print(json.dumps(review(),ensure_ascii=False,indent=2))
