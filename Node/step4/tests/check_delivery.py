"""Check final documents and data, without granting any new inferential eligibility."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common4 import *
import fitz
from urllib.parse import unquote
def main():
 checks=[];bad=[];links=0
 for folder in [R]+[p for p in R.iterdir()if p.is_dir()and not p.name.startswith('.')]:
  for p in folder.glob('*.md'):
   for path in re.findall(r'\]\(([^)\s]+)\)',p.read_text(encoding='utf-8-sig')):
    if path.startswith(('http:','https:','mailto:','#')):continue
    links+=1
    target=p.parent/unquote(path.split('#')[0])
    if not target.exists() and target!=R/'reproducibility/delivery.json':bad.append((str(p.name),path))
 assert not bad,bad
 for f,n,count in [('decision',2,0),('report',14,8),('revision/report',5,2)]:
  block=(R/(f+'.html')).read_text(encoding='utf8')
  assert block.count('<img ')==count
  d=fitz.open(R/(f+'.pdf'));assert len(d)==n and sum(len(x.get_images())for x in d)==count
  text=' '.join(p.get_text()for p in d)
  required=['20.85','41.8','0.449','1.70728','1.64906','0.058216','2.054','0.953','0.505','0.686','8.865','W/通道','474']
  required+=['15.25','10.625','473.23521','475.04259','277','221','110'] if f.startswith('revision/')else ['230.26','87.6']
  assert '\ufffd'not in text
  for corpus in (text,block,(R/(f+'.md')).read_text('utf8')):
   compact=''.join(corpus.split())
   assert all(w in compact for w in required),(f,[w for w in required if w not in compact])
  assert not any(w in text for w in ['1.729879','1.650102','0.079776']) or f.startswith('revision/')
  for page in d:
   assert len(page.get_text())>300
   assert all(y[0]>=-1 and y[2]<=page.rect.width+1 and y[3]<=page.rect.height+1 for y in page.get_text('blocks'))
   assert not any(x.get('uri','').startswith('file:')for x in page.get_links())
  checks.append(dict(name=f,pages=len(d),figures=count,pdf_sha256=sha(f+'.pdf'),html_sha256=sha(f+'.html'),md_sha256=sha(f+'.md')))
 replay=json.loads((R/'reproducibility/replay.json').read_bytes());assert replay['passed']and not replay['changed']
 a=read('reproducibility/replay_files.csv');assert len(a)==replay['checked']and all(sha(r['path'])==r['second_sha256']==r['first_sha256'] for r in a)
 for r in read('reproducibility/input_manifest.csv'):assert sha(REPO/r['repo_path'])==r['sha256']
 fields=[x['field'] for x in read('results/field_dictionary.csv')];assert fields==list(read('results/step5_interface.csv')[0])
 assert not {'revision/standalone.csv','revision/worktree.json','revision/kit_strict.json','revision/crosscheck.csv'}&{x['path']for x in a}
 standalone=read('revision/standalone.csv');assert len(standalone)==9
 assert all(x['exit_code']=='0'and sha(x['command'].split()[4])==x['script_sha256'] for x in standalone)
 assert len(read('revision/crosscheck.csv'))==221 and all(yes(x['passed'])for x in read('revision/crosscheck.csv'))
 assert json.loads((R/'revision/kit_strict.json').read_bytes())['status']=='CHECKED_SUBSET_OK'
 info=dict(status='PASS',documents=checks,local_links=links,broken_links=bad,matched_replay_files=len(a),upstream_verified=len(read('reproducibility/input_manifest.csv')),fields=len(read('results/field_dictionary.csv')))
 save('reproducibility/delivery.json',info);print(info)
if __name__=='__main__':main()
