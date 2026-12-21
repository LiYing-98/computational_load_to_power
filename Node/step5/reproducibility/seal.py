"""One-off local acceptance. Run after replay, documentation, render and frozen checks."""
from pathlib import Path
import sys,shutil,tempfile,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common5 import *
import fitz
D=R/'reproducibility'
def doc(k):return json.loads((R/k).read_bytes())
def invoke(root,tables=False):
 res=subprocess.run([sys.executable,'-I','-B','-X','utf8','reproducibility/review.py',*(['--tables'] if tables else [])],cwd=root,capture_output=True,encoding='utf8')
 if res.returncode:raise RuntimeError(res.stderr)
 return json.loads(res.stdout)
def entries():
 def candidates():
  for parent,child,files in os.walk(R):
   child[:]=[x for x in child if x not in ('.runtime','__pycache__','.git','.pytest_cache')]
   for name in files:yield R/Path(parent)/name
 for p in sorted(candidates()):
  key=p.relative_to(R)
  if any(x in key.parts for x in ['.runtime','__pycache__','.git','.pytest_cache'])or not p.is_file()or p in (D/'files.csv',D/'public_manifest.csv'):continue
  assert p.resolve().is_relative_to(R)
  yield key.as_posix(),p
def manifests():
 names=['GITHUB_REVIEW_GUIDE.md','NOTICE.md','analysis_drift.csv','analysis_evidence.csv','.gitattributes']
 items=[dict(path=k,bytes=p.stat().st_size,sha256=sha(p)) for k,p in entries()]
 out('reproducibility/files.csv',[x for x in items if x['path'] not in names])
 items.append(dict(path='reproducibility/files.csv',bytes=(D/'files.csv').stat().st_size,sha256=sha(D/'files.csv')))
 out('reproducibility/public_manifest.csv',[dict(x,role='review' if x['path'] in names else 'research') for x in items])
def main():
 assert __debug__
 prev=doc('reproducibility/replay_previous.json');same=doc('reproducibility/replay_current.json')
 legacy=doc('revision/tests/original/replay_current.json')
 assert len(legacy)==258 and len(doc('revision/tests/original/render.json')['report'])==18
 assert prev==same==doc('revision/tests/first_fingerprints.json')
 assert set(legacy)<=set(same)
 assert len(read('revision/file_changes.csv'))==len(set(legacy)|set(same))
 for f,s in same.items():assert sha(f)==s,(f,s)
 assert all(legacy[k]==v for k,v in doc('reproducibility/initial_current.json').items())
 assert doc('reproducibility/initial_current.json')==doc('reproducibility/initial_previous.json')
 assert doc('revision/tests/final_history.json')['changed']==[] and doc('revision/tests/final_history.json')['matched_git_status']
 assert doc('audit/final_history.json')['changed']==[] and doc('audit/final_history.json')['matched_git_status']
 git=lambda *a:subprocess.check_output(['git','--no-optional-locks',*a],cwd=R).rstrip(b'\n\r')
 assert hashlib.sha256(git('status','-sb','--untracked-files=normal')).hexdigest()==doc('revision/tests/start.json')['sha256']==doc('audit/start.json')['sha256']
 assert all(sha('.runtime/kit/'+r['path'])==r['sha256'] for r in read('.runtime/kit/checksums.csv'))
 assert doc('audit/check_inputs.json')['kit_issues']==[]
 layout=doc('reproducibility/render.json');papers={}
 for k in ['report','decision','revision/report']:
  source=(R/(k+'.md')).read_text('utf8');n=len(source.split('\n---\n'));figs=source.count('![')
  assert n==(R/(k+'.html')).read_text('utf8').count('<article>') and n>0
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
 assert {p.name for p in (R/'figures').glob('*.png')}==set(re.findall(r'!\[[^\]]*\]\(figures/([^)]+\.png)\)',(R/'report.md').read_text('utf8')))
 rev=invoke(R,True);save(D/'public_check.json',rev)
 ledger=read('tests/ledger_results.csv');queries=read('tests/query_results.csv');log=read('reproducibility/commands.csv')
 assert all(x['exit_code']=='0' for x in log)
 tests,=[x for x in log if 'unittest' in x['command']]
 methods=int(re.search(r'Ran (\d+) tests',tests['stderr'])[1]);assert 'OK'in tests['stderr']
 import ast
 def count(p):return sum(isinstance(n,ast.FunctionDef) and n.name.startswith('test_') for n in ast.walk(ast.parse(p.read_text('utf-8-sig'))))
 assert methods==sum(count(p) for p in (R/'tests').glob('test*.py'))
 assert len(read('revision/tests/original/commands.csv'))==21 and any('Ran 9 tests' in x['stderr'] for x in doc('revision/tests/original/checks.json'))
 stats=Counter(x['origin']for x in ledger)
 assert stats=={'kit':42,'extension':110}and len(queries)==32
 assert len(read('results/field_dictionary.csv'))==len(header('step6_v51'))
 assert header('step6_v51')==list(read('results/step6_interface.csv')[0])
 assert all(yes(r['passed']) for r in ledger+queries)
 assert len(read('audit/bw_benchmark.csv'))==336
 assert all(x['passed']=='True'for x in read('audit/bw_benchmark.csv'))
 if sys.argv[1:]==['--prepare']:
  manifests();print('independent table checks passed, candidate manifests ready');return
 assert not sys.argv[1:]
 receipt=dict(status='PASS',claim='methods and evidence handoff only',historical_review='re-executed, offline',version='5.1',kit_inputs=len(read('.runtime/kit/checksums.csv')),upstream_changed_reviewed=7,deterministic_outputs=len(same),cache_replay_passes=2,command_count=len(log),standalone_copy='PASS python -I -B -X utf8 reproducibility/review.py, no upstream inputs',independent=rev,tests=dict(methods=methods,approval=len(read('revision/tests/approval.csv')),bidirectional=len(read('revision/tests/bidirectional.csv')),calibration=len(read('revision/blackwell/calibration_errors.csv')),synthetic_masks=len(read('revision/orfeo/mask/synthetic.csv')),additional_account_and_events=sum(len(read('revision/tests/account/'+n+'.csv')) for n in ('gpu','actions','scaling')),accounting=dict(stats),extra_queries=len(queries),expected_reference_checks=336),reports=papers,frozen=doc('revision/tests/final_history.json'),observations='X only, zero approved B/R values',not_run=['uncached rebuild on new host','GPU retraining','independent end-to-end node forecast','live measurement','scheduling','git publish','Node_step6'])
 from matrix5 import matrix
 matrix(receipt)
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
 matrix(receipt);manifests()
 assert invoke(R)==rev
 with tempfile.TemporaryDirectory(dir=R/'.runtime',prefix='offline_')as tmp:
  temp=Path(tmp)
  for k,f in [*entries(),('reproducibility/files.csv',D/'files.csv'),('reproducibility/public_manifest.csv',D/'public_manifest.csv')]:
   dest=temp/k;dest.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(f,dest)
  assert not (temp/'.runtime').exists()and invoke(temp)==rev
 print('PASS',len(allfiles),links,papers)
def seal52():
 # Historical receipts are immutable. Build just the current content manifests.
 if not __debug__:raise RuntimeError('enable assertions')
 check=invoke(R,True)
 assert check['version']=='5.2' and check['program_patch']['methods']==38
 assert doc('revision/patch52/acceptance.json')['version']=='5.2'
 manifests()
 assert invoke(R)==check
 print('5.2 PASS',len(read('reproducibility/public_manifest.csv')))
if __name__=='__main__':seal52()
