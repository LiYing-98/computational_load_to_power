"""One-off local acceptance. Run after replay, documentation, render and frozen checks."""
from pathlib import Path
import sys,shutil,tempfile,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common5 import *
import fitz
D=R/'reproducibility'
def doc(k):return json.loads((R/k).read_bytes())
def invoke(root):
 res=subprocess.run([sys.executable,'-I','-B','-X','utf8','reproducibility/review.py'],cwd=root,capture_output=True,encoding='utf8')
 if res.returncode:raise RuntimeError(res.stderr)
 return json.loads(res.stdout)
def entries():
 for p in sorted(R.rglob('*')):
  key=p.relative_to(R)
  if any(x in key.parts for x in ['.runtime','__pycache__','.git','.pytest_cache'])or not p.is_file()or p==D/'files.csv':continue
  assert p.resolve().is_relative_to(R)
  yield key.as_posix(),p
def main():
 assert __debug__
 prev=doc('reproducibility/replay_previous.json');same=doc('reproducibility/replay_current.json')
 assert prev==same and len(same)==258
 for f,s in same.items():assert sha(f)==s,(f,s)
 assert all(same[k]==v for k,v in doc('reproducibility/initial_current.json').items())
 assert doc('reproducibility/initial_current.json')==doc('reproducibility/initial_previous.json')
 assert doc('audit/final_history.json')['changed']==[] and doc('audit/final_history.json')['matched_git_status']
 git=lambda *a:subprocess.check_output(['git','--no-optional-locks',*a],cwd=R).rstrip(b'\n\r')
 assert hashlib.sha256(git('status','-sb','--untracked-files=normal')).hexdigest()==doc('audit/start.json')['sha256']
 assert all(sha('.runtime/kit/'+r['path'])==r['sha256'] for r in read('.runtime/kit/checksums.csv'))
 assert doc('audit/check_inputs.json')['kit_issues']==[]
 layout=doc('reproducibility/render.json');papers={}
 for k,n,figs in [('report',18,8),('decision',2,0)]:
  with fitz.open(R/(k+'.pdf'))as pdf:
   assert len(pdf)==n==len(layout[k]);assert sum(len(page.get_images()) for page in pdf)==figs
   for i,page in enumerate(pdf):
    body=page.get_text()
    assert len(body)>350 and 'NODE 05'in body and '\ufffd'not in body
    assert layout[k][i][2]>=14 and layout[k][i][3]<=1
    pix=page.get_pixmap(matrix=fitz.Matrix(.55,.55))
    assert pix.width>300 and pix.height>440
   papers[k]=dict(pages=n,images=figs,min_gap_px=min(z[2]for z in layout[k]),sha256=sha(k+'.pdf'))
 for f in (R/'figures').glob('*.png'):
  assert f.with_suffix('.svg').is_file() and len(read(f.with_suffix('.csv')))>0
 assert len(list((R/'figures').glob('*.png')))==8
 rev=invoke(R);save(D/'public_check.json',rev)
 ledger=read('tests/ledger_results.csv');queries=read('tests/query_results.csv');log=read('reproducibility/commands.csv')
 assert len(log)==21 and all(x['exit_code']=='0'for x in log) and any('Ran 9 tests'in x['stderr']and'OK'in x['stderr'] for x in log)
 stats=Counter(x['origin']for x in ledger)
 assert stats=={'kit':42,'extension':110}and len(queries)==32
 assert len(read('results/field_dictionary.csv'))==67
 assert all(x['passed']=='True'for x in read('audit/bw_benchmark.csv'))
 with tempfile.TemporaryDirectory(dir=R/'.runtime',prefix='offline_')as tmp:
  temp=Path(tmp)
  for k,f in entries():
   dest=temp/k;dest.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(f,dest)
  assert not (temp/'.runtime').exists()and invoke(temp)==rev
 receipt=dict(status='PASS',claim='methods and evidence handoff only',historical_review='re-executed, offline',kit_inputs=19,upstream_changed_reviewed=7,deterministic_outputs=len(same),cache_replay_passes=2,command_count=len(log),standalone_copy='PASS python -I -B -X utf8 reproducibility/review.py, no upstream inputs',independent=rev,tests=dict(methods=9,accounting=dict(stats),extra_queries=len(queries),expected_reference_checks=336),reports=papers,frozen=doc('audit/final_history.json'),observations='X only, zero approved B/R values',not_run=['uncached rebuild on new host','GPU retraining','independent end-to-end node forecast','live measurement','scheduling','git publish','Node_step6'])
 save(D/'acceptance.json',receipt)
 allfiles=list(entries());links=0
 for k,p in allfiles:
  if p.suffix=='.md':
   for name in re.findall(r'\]\(([^)]+)\)',p.read_text('utf-8-sig')):
    if name.startswith(('http:','https:','#')):continue
    dest=(p.parent/name.split('#')[0]).resolve()
    assert dest.exists()or dest==D/'files.csv',(k,name)
    links+=1
  if p.suffix in ('.csv','.json','.py','.cjs','.html','.md'):
   assert not re.search(rb'(?i)(?:[a-z]:[/\\](?:users|agent|my_work)|github_pat_[A-Za-z0-9_]{22}|gh[pousr]_[a-zA-Z0-9]{20}|https?://[^/\s]+:[^/\s]+@)',p.read_bytes()),k
 receipt.update(local_links=links,files_excluding_manifest=len(allfiles));save(D/'acceptance.json',receipt)
 out('reproducibility/files.csv',[dict(path=k,bytes=f.stat().st_size,sha256=sha(f))for k,f in allfiles])
 assert invoke(R)==rev
 print('PASS',len(allfiles),links,papers)
if __name__=='__main__':main()
