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
 for f,n,count in [('decision',2,0),('report',14,8)]:
  block=(R/(f+'.html')).read_text(encoding='utf8')
  assert block.count('<img ')==count
  d=fitz.open(R/(f+'.pdf'));assert len(d)==n and sum(len(x.get_images())for x in d)==count
  text=' '.join(p.get_text()for p in d)
  assert all(w in text for w in ['20.85','41.8','230.26','0.449','87.6'])and '\ufffd'not in text
  for page in d:
   assert len(page.get_text())>300
   assert all(y[0]>=-1 and y[2]<=page.rect.width+1 and y[3]<=page.rect.height+1 for y in page.get_text('blocks'))
   assert not any(x.get('uri','').startswith('file:')for x in page.get_links())
  checks.append(dict(name=f,pages=len(d),figures=count,pdf_sha256=sha(f+'.pdf'),html_sha256=sha(f+'.html'),md_sha256=sha(f+'.md')))
 replay=json.loads((R/'reproducibility/replay.json').read_bytes());assert replay['passed']and not replay['changed']
 a=read('reproducibility/replay_files.csv');assert len(a)==replay['checked']and all(sha(r['path'])==r['second_sha256']==r['first_sha256'] for r in a)
 for r in read('reproducibility/input_manifest.csv'):assert sha(REPO/r['repo_path'])==r['sha256']
 info=dict(status='PASS',documents=checks,local_links=links,broken_links=bad,matched_replay_files=len(a),upstream_verified=len(read('reproducibility/input_manifest.csv')),fields=len(read('results/field_dictionary.csv')))
 save('reproducibility/delivery.json',info);print(info)
if __name__=='__main__':main()
