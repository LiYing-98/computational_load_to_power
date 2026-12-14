"""Read-only snapshots for the previous stages and the current working tree."""
from pathlib import Path
import sys,subprocess as sp,json,hashlib,datetime,os
ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]
CPU=REPO/'CPU/step1'
REF='65c416960b74a5515bcb0ebee896e96945ec8d45'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(*args):return sp.check_output(['git','--no-optional-locks','-c','core.quotepath=false',*args],cwd=REPO)
def snapshot(when):
    out=ROOT/'reproducibility'/f'history_{when}.json'
    if when=='before' and out.exists():raise FileExistsError(out)
    status=[x for x in git('status','--porcelain=v1','-uall','-z').decode().split('\0') if x and not x.startswith('?? CPU/step2/')]
    m=CPU/'reproducibility/artifact_manifest.json'
    files={CPU/k:v['sha256'] for k,v in json.loads(m.read_bytes())['files'].items()}
    files[m]=None
    for f in ['step3/reports/rapl_zone_identity_check.md','step3/analysis/rapl_zone_identity_evidence.json','step8/09_final_evaluation/final_research_report.md','step8_exp_1/reports/data_and_comparability.md','step8_exp_1_2/00_protocol/study_scope.md','CPU/step1/run.py','CPU/step1/Codex_CPU_step1_研究任务书.md']:
        files[REPO/f]=None
    pub=CPU/'.runtime/github_cpu_release_50717fe/files'
    mp=pub/'reproducibility/artifact_manifest.json'
    if mp.exists():
        files[mp]=None
        assert json.loads(mp.read_bytes())['original_manifest_sha256']==sha(m)
        files[pub/'analysis_runs.csv']=json.loads(mp.read_bytes())['files']['analysis_runs.csv']['sha256']
        files[pub/'01_data/paired_run_master.csv']=json.loads(mp.read_bytes())['files']['01_data/paired_run_master.csv']['sha256']
    result={}
    for p,value in files.items():
        digest=sha(p)
        assert not value or digest==value,p
        result[p.relative_to(REPO).as_posix()]=digest
    name='AI算力任务到功率曲线建模_阶段性课题认知.md'
    b=(REPO/name).read_bytes() if (REPO/name).is_file() else git('show',REF+':'+name)
    result[name if (REPO/name).is_file() else REF+':'+name]=hashlib.sha256(b).hexdigest()
    output=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),head=git('rev-parse','HEAD').decode().strip(),
        status_without_new_stage=status,source_sha256=result,raw_inputs='NLR only; no GPU predictor loaded')
    if when=='after':
        before=json.loads((ROOT/'reproducibility/history_before.json').read_bytes())
        output['matches']={k:output[k]==before[k] for k in ('head','status_without_new_stage','source_sha256')}
    out.write_text(json.dumps(output,ensure_ascii=False,indent=1),encoding='utf8')
    print(output['head'],len(status),len(result),output.get('matches'))
    assert all(output.get('matches',{}).values())
if __name__=='__main__':snapshot(sys.argv[1])
