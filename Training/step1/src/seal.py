from pathlib import Path
import hashlib, csv, datetime, sys, json, subprocess, platform, os
R=Path.cwd().parents[1]
def sha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(*s):
 return subprocess.check_output(['git','--no-optional-locks','-C',str(R),*s]).decode('utf-8').strip()
def snapshot():
 changes=git('status','--porcelain=v1','-uall','--','.',':(exclude)Training/step1')
 return dict(branch=git('branch','--show-current'),head=git('rev-parse','HEAD'),changes=len(changes.splitlines()),status_sha256=hashlib.sha256(changes.encode()).hexdigest(),location='Training/step1',reference='45aa89f4d9b39fa46b67d375d905f86f101cb536',reference_in_local_git=False)
if __name__=='__main__':
 for d in '.runtime audit reports data results reproducibility sources figures tests'.split():Path(d).mkdir(exist_ok=True)
 paths=['README.md','step5/config/gpu_hardware_specs.json']+['CPU/step2/'+p for p in ['01_data/archive_inventory.csv','01_data/raw/dataset.zip','01_data/archive_receipt.json','01_sources/references/paper.pdf','01_sources/references/license.html','00_protocol/upstream_license_and_citation.md','reports/measurement_audit.md','01_data/channel_dictionary.csv','01_data/domain_evidence_matrix.csv','02_state_power/training_boundary.csv']]
 paths+=[p.relative_to(R).as_posix() for p in (R/'CPU/step2/01_sources/references/implementation').rglob('*.py')]
 paths+=['../'+p.relative_to(R.parent).as_posix() for p in (R.parent/'analysis/literature_corpus').glob('*Vercellino*.txt')]
 with open('audit/before_main.csv','x',encoding='utf8',newline='') as f:
  w=csv.writer(f);w.writerow(['path','sha256'])
  for p in paths:
   if (R/p).is_file():w.writerow([p,sha(R/p)])
 st=snapshot()
 Path('.runtime/preexisting.txt').write_text(git('status','--porcelain=v1','-uall','--','.',':(exclude)Training/step1'),encoding='utf8')
 st.update(registered=datetime.datetime.now().astimezone().isoformat(),protocol_sha256=sha('audit/protocol.md'),python=sys.version,os=platform.platform())
 Path('audit/start.json').write_text(json.dumps(st,indent=2))
 print(st)
