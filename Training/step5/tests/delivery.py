"""Local release audit. Defaults to an offline, read-only manifest check."""
import sys, argparse, subprocess, re, os, math, csv, hashlib, json
from pathlib import Path
from collections import Counter
from datetime import datetime
from urllib.parse import unquote
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common import S,T,R,W,K,O,BASE,digest,read,load,save,put,now
manifest='reproducibility/files.csv'
assert S==O,'verify only the formal handoff'
def formal():
    for directory,dirs,names in os.walk(S,followlinks=False):
        dirs[:]=[x for x in dirs if x not in ('.runtime','__pycache__')]
        for name in sorted(names):
            p=Path(directory)/name
            n=p.relative_to(S).as_posix()
            if n==manifest:continue
            assert p.resolve().is_relative_to(S) and not p.is_symlink(),n
            yield n
def inventory():
    return [dict(path=n,bytes=(S/n).stat().st_size,sha256=digest(S/n)) for n in sorted(formal())]
def verify():
    rows=read(S/manifest)
    a={x['path']:(int(x['bytes']),x['sha256']) for x in rows}
    b={x['path']:(x['bytes'],x['sha256']) for x in inventory()}
    dif=[k for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)]
    assert len(a)==len(rows) and not dif and all(n>0 for n,h in b.values()),dif
    res=dict(result='PASS',manifest_entries=len(b),bytes_excluding_manifest=sum(n for n,h in b.values()),manifest_sha256=digest(S/manifest))
    print(json.dumps(res,ensure_ascii=False))
    return res
def build():
    from bs4 import BeautifulSoup
    from PIL import Image
    from inputs import status
    from dictionary import table
    log=[];rc=[]
    def run(file,*args):
        prog=Path(file);here=prog if prog.is_absolute() else S/prog
        label='KIT/'+here.relative_to(K).as_posix() if here.is_relative_to(K) else here.relative_to(S).as_posix()
        cmd=[sys.executable,'-B','-X','utf8',str(here),*args]
        p=subprocess.run(cmd,capture_output=True,cwd=S,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1'))
        rec=dict(command='python -B -X utf8 '+label+' '+' '.join(args),program_sha256=digest(here),exit_code=p.returncode,stdout=p.stdout.decode('utf8').strip(),stderr=p.stderr.decode('utf8',errors='replace').strip())
        log.append(rec);assert not p.returncode,rec
        return rec
    def check(scope,case,method,expected,actual,tolerance,evidence,action='保留',status='PASS'):
        if status=='PASS':
            if tolerance:assert abs(float(actual)-float(expected))<=float(tolerance),(method,actual,expected)
            else:assert str(expected)==str(actual),(method,actual,expected)
        else:assert status=='BLOCKED' and action
        assert (S/evidence).is_file(),evidence
        rc.append(dict(check_id='RC%03d'%(1+len(rc)),scope=scope,case_or_run=case,method=method,expected=expected,actual=actual,
                       tolerance=tolerance,status=status,evidence=evidence,action=action))
    start=now()
    def required(n):
        p=S/n
        assert p.resolve().is_relative_to(S) and p.is_file() and p.stat().st_size,n
    acc=read(S/'audit/acceptance.csv')
    assert [x['task'] for x in acc]==['T%02d'%i for i in range(10)]
    assert [(x['task'],x['status']) for x in acc if x['status']!='PASS']==[('T06','BLOCKED')]
    for a in acc:assert a['limitation'] and a['next_action']
    unresolved=read(S/'audit/unresolved.csv')
    for r in unresolved:required(r['evidence']);assert r['needed'] and r['status']=='BLOCKED'
    checks=read(S/'audit/independent/checks.csv')
    assert len(checks)==151
    for x in checks:
        assert x['status']=='PASS' and float(x['max_abs_diff'])<=float(x['tolerance']) and int(x['comparisons'])>0
        assert abs(float(x['max_abs_diff']))>=0
        check('独立计算',x['worst_case'],x['test']+'，比较 '+x['comparisons']+' 次，检验最大绝差',0,x['max_abs_diff'],x['tolerance'],
           'audit/independent/checks.csv',x['basis'])
    cyc=read(S/'audit/independent/cycles.csv')
    assert len(cyc)==20 and sum(int(x['quarters']) for x in cyc)==90
    for x in cyc:
        assert x['status']=='PASS'
        check('短周期独算',x['run_id']+' offset='+x['offset_s'],'分组与边界跨块差，W',0,
              max(float(x[t]) for t in ['level_diff_W','max_q_diff_W']),1e-5,'audit/independent/cycles.csv','同主检 W 容差')
    versions=read(S/'audit/versions.csv')
    assert load(S/'audit/preflight_fixed.json')['state']=='MATCH' and load(S/'audit/preflight.json')['state']=='REVIEW'
    check('输入','35 项','指定提交字节、哈希与 Git 树精确命中',35,sum(x['pinned']=='EXACT' and x['commit']==BASE for x in versions),0,'audit/versions.csv')
    assert (K/'review/NLR_NOTICE.md').read_bytes()==(S/'audit/NLR_NOTICE.md').read_bytes()
    reg=['registration','reading_time','exploratory','forecast_lock','supplement','shortcycle']
    timestamps=[]
    for n in reg:
        z=load(S/f'audit/{n}.json')
        timestamps.append(datetime.fromisoformat(z['time']))
        if 'file' in z:assert z['sha256']==digest(S/z['file']),n
        else:
            for name,h in z['sha256'].items():assert digest(S/name)==h,name
    assert timestamps==sorted(timestamps)
    for n,h in load(S/'audit/split_lock.json').items():assert digest(S/'audit'/n)==h
    for n,h in load(S/'audit/plots_before_statistics.json').items():assert digest(S/'figures/atlas'/(n+'.png'))==h
    check('顺序','预案及后增假设','登记、读图、探索、预测与后增检查时点及摘要',6,len(timestamps),0,'audit/inheritance.md')
    streams=read(S/'audit/raw_match.csv');assert len({(x['run_id'],x['host_id']) for x in streams})==299
    check('计量','原始包与匿名缓存','逐机两类原始流',598,len(streams),0,'audit/raw_match.csv')
    case=read(S/'audit/isolation.csv')
    check('隔离','全部折','替换、删除、扰动顺序，复核预测和参数摘要',368,sum(x['prediction']==x['after_replacement']==x['after_deletion'] and x['params']==x['changed_params'] and x['status']=='PASS' and int(x['n_methods'])==13 for x in case),0,'audit/isolation.csv')
    edges=read(S/'audit/boundaries.csv')
    check('历史边界','真实目标与反事实','同组、时钟、主机、空历史、正对照及无锚点',46,sum(x['status']=='PASS' and abs(float(x['donor_control_delta_W'])-1)<1e-9 for x in edges),0,'audit/boundaries.csv')
    dc=read(S/'audit/decision_check.csv')
    check('判断','四对候选与三个群体','独立计算共同样本数、方向与增益',12,sum(x['main_diagnostic']==x['independent'] and x['aligned']=='True' for x in dc),0,'audit/decision_check.csv')
    a=read(S/'tests/boundary_cases.csv')
    check('接口','真实函数和命令行','包括冲突拒绝、已知零及部分支持',39,sum(x['wanted']==x['observed'] and x['api_cli_equal']=='True' and x['status']=='PASS' for x in a),0,'tests/boundary_cases.csv')
    run(K/'examples/check.py','tests/actual.json')
    check('合成题','执行包','包内标准程序复核实际入口与独立题目',13,len(load(S/'tests/actual.json')),0,'tests/actual.json')
    q=load(S/'plans/requests.json');a=load(S/'plans/result.json')
    reply=run('src/planner.py','plans/requests.json')
    answer=json.loads(reply['stdout'])
    assert [{'plan_id':x['plan']['plan_id'],**y} for x,y in zip(q,answer,strict=True)]==a
    reply['output_sha256']=hashlib.sha256(reply.pop('stdout').encode()).hexdigest()
    check('计划','全部 19 情景','命令行逐字段对计划结果，含 1 个预期拒绝',19,len(answer),0,'plans/result.json')
    cm=load(S/'reproducibility/commands.json')
    for r in cm:
        prg=r['command'].split()[4]
        p=K/prg[4:] if prg.startswith('KIT/') else S/prg
        assert r['exit_code']==0 and digest(p)==r['program_sha256'],prg
    check('空目录','最终复跑','运行脚本未变化且正常退出',26,len(cm),0,'reproducibility/commands.json')
    replay=load(S/'reproducibility/replay.json');assert replay['ok']
    listing=read(S/'reproducibility/replay_files.csv')
    for x in listing:assert x['status']=='PASS' and digest(S/x['path'])==x['original'],x['path']
    check('复现','生成物','逐文件或稳定回执一致',151,len(listing),0,'reproducibility/replay_files.csv')
    check('复现','26 表','核心数值逐键最大绝差',0.0,float(replay['max_abs_difference']),0,'reproducibility/replay_numbers.csv')
    assert sum(int(z['numeric_values']) for z in read(S/'reproducibility/replay_numbers.csv'))==replay['observed_values']
    for s in ('readable','platform'):
        x=[r for r in read(S/'results/summary.csv') if r['scheme']==s]
        assert x and all(r['n']=='0' and not r['MAE_W'] for r in x)
        check('T06',s,'检验无可比历史时覆盖与空值','有直接合格历史','0，精度空白','', 'results/summary.csv',
              '补具有可读时刻的时序日志' if s=='readable' else '补第二平台同域完整标签','BLOCKED')
    run('src/review.py')
    v=load(S/'reproducibility/review.json');assert v['status']=='PASS' and not v['errors']
    check('审阅页','两种视口','逐折各模型显示值与原生、回退、未知分支',1840,v['result']['models'],0,'reproducibility/review.json')
    figs=read(S/'figures/index.csv')
    for x in figs:
        assert x['data_keys'] and x['path'] and x['unit']
        with Image.open(S/x['path']) as img:img.verify()
    assert len({x['run_id'] for x in read(S/'figures/panels.csv')})==46
    check('图件','46 个面板及专题','可解码文件数与索引',23,len(figs),0,'figures/index.csv')
    pdf=load(S/'reproducibility/brief.json')
    assert pdf['status']=='PASS' and pdf['sha256']==digest(S/'reports/brief.pdf')
    check('审查摘要','A4 六页','逐页读取文字、关键值和授权声明并核实成品摘要',6,sum(x['status']=='PASS' for x in pdf['pages']),0,'reproducibility/brief.json')
    put('audit/rechecks.csv',rc)
    for a in acc:required(a['evidence'])
    run('src/dictionary.py')
    tabs=read(S/'audit/tables.csv')
    assert set(x['path'] for x in tabs)==set(table),[p for p in table if not (S/p).exists()]
    templates=sorted((K/'templates').rglob('*.csv'))
    for tpl in templates:
        fp=S/tpl.relative_to(K/'templates')
        def hdr(p):
            with p.open(encoding='utf-8-sig',newline='') as h:return next(csv.reader(h))
        with fp.open('rb') as g:assert g.read(3)==b'\xef\xbb\xbf'
        cap=hdr(tpl);assert hdr(fp)[:len(cap)]==cap,fp
    assert len(templates)==14
    run(K/'tools/check.py','--handoff','.')
    docs=[S/'README.md',*sorted((S/'reports').glob('*.md')),*sorted((S/'audit').glob('*.md'))]
    links=0
    created={manifest,'audit/status.json','reproducibility/handoff.json'}
    def link(p,t):
        nonlocal links
        if not t or t.startswith(('https:','http:','#','mailto:')):return
        h=(p.parent/unquote(t.split('#')[0])).resolve()
        assert h.is_relative_to(S) and (h.is_file() or h.relative_to(S).as_posix() in created),(p,t)
        links+=1
    for md in docs:
        for href in re.findall(r'\]\(([^)]*)\)',md.read_text(encoding='utf-8-sig')):link(md,href)
    page=S/'reports/review.html'
    soup=BeautifulSoup(page.read_text(encoding='utf8'),'html.parser')
    for x in soup.select('a[href],img[src]'):link(page,x.get('href',x.get('src')))
    keys=load(S/'audit/begin.json');git=status()
    for n in ('start','begin','end'):
        d=load(S/f'audit/{n}.json')
        assert all(d[k]==g for k,g in git.items()),n
    files=read(S/'reproducibility/protected.csv')+read(S/'audit/external/other_protected.csv')
    print('Checking protected inputs',len(files),flush=True)
    for x in files:
        p=W/(x.get('project_path') or x['path_from_workspace'])
        assert p.stat().st_size==int(x['bytes']) and digest(p)==x['sha256'],p.name
    assert status()==git
    outcome='incomplete' if any(x['status']=='FAIL' for x in acc) else 'completed_with_blockers' if any(x['status']=='BLOCKED' for x in acc) else 'completed'
    result=dict(status=outcome,review='awaiting scientific review',frozen=False,study='Training_step5',
            tasks=dict(Counter(a['status'] for a in acc)),blocked=[r['task'] for r in acc if r['status']=='BLOCKED'],
            external_items=len(unresolved),rechecks=Counter(x['status'] for x in rc),independent_groups=len(checks),
            independent_comparisons=sum(int(x['comparisons']) for x in checks),cycles=len(cyc),forecast_locks=load(S/'audit/forecast_lock.json')['requests'],
            plans=len(answer),figures=len(figs),registered_tables=len(tabs),template_headers=len(templates),replay=replay,
            checked_existing_inputs=len(files),git_except_step5=git['outside_sha256'],completed_at=now())
    save('audit/status.json',result)
    save('reproducibility/handoff.json',dict(result='PASS',start=start,finished=now(),scientific_status=outcome,log=log,
        protected_objects=len(files),outside_git_unchanged=True,local_links_checked=links,
        unique_keys_all_tables=True,registered_tables=len(tabs),registered_records=sum(int(x['rows']) for x in tabs),
        template_headers=[str(x.relative_to(K/'templates').as_posix()) for x in templates],
        check_source_sha256=digest(Path(__file__)),replay_driver_sha256=digest(S/'run.py'),
        command='python -B -X utf8 tests/delivery.py --build',manifest='reproducibility/files.csv excludes only itself, transient .runtime and bytecode caches'))
    put(manifest,inventory())
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    ap=argparse.ArgumentParser();g=ap.add_mutually_exclusive_group()
    g.add_argument('--build',action='store_true');g.add_argument('--verify',action='store_true')
    if (S/'PUBLIC_MANIFEST.csv').is_file():
        if ap.parse_args().build: sys.exit('Archived review copy. Use --verify. Full rebuild requires the authorized research workspace.')
        sys.exit(subprocess.call([sys.executable,'-B',str(S/'review.py')],cwd=S))
    if ap.parse_args().build:build()
    verify()
