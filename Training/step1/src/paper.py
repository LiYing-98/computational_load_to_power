"""Paper transcription and page-level checks, uses bundled pypdfium2."""
from pathlib import Path
import re,sys,csv,pypdfium2 as pdf
def build(out):
 p=Path(out)/'nlr';p.mkdir(exist_ok=True,parents=True)
 doc=pdf.PdfDocument('../../CPU/step2/01_sources/references/paper.pdf')
 a=[];lit=[]
 for page,task,table,expected in [(16,'LoRA',1,4),(20,'SD',2,5)]:
  text=doc[page-1].get_textpage().get_text_range().replace(',','')
  assert f'Table {table}:' in text and 'six replicate' in text
  rows=[x for x in text.splitlines() if x.count('±')==4]
  assert len(rows)==expected
  for r in rows:
   n,d,sd,e,se,speed,ep,sep,ev,sev=r.replace('±','').split()
   key=task+'-'+n.zfill(2);ref=f'p{page} T{table} {n} nodes'
   a.append(dict(config_id=key,paper_ref=ref,caption_n=6,duration_s=d,sd_printed=sd,epoch_s=e,epoch_spread_s=se,epoch_count=ep,epoch_spread=sep,evaluations=ev,eval_spread=sev,speedup_printed=speed))
   for name,val,unit in [('runtime',d,'s'),('epoch runtime',e,'s'),('epochs',ep,'epoch'),('evaluations',ev,'count')]:
    lit.append(dict(summary_id=f'T{table}-{n}-{name}',source_id='S01',family_id='NLR312',paper_version='2604.07345v1',page_table_row=ref,original_run_key=key,model_id='Llama2 70B' if table==1 else 'SD v2',training_method=task,hardware=f'{n} × 4 H100',boundary='workload',scope='paper configurations',statistic=name+' mean',unit=unit,value=val,duration_s=d,n_reported='6 (caption)',provenance='CPU/step2/01_sources/references/paper.pdf',allowed_use='仅论文汇总',overlap_key=key,limitations='图题次数与发布作业数不全相符'))
 for fname,data in [('paper',a),('literature',lit)]:
  with (p/(fname+'.csv')).open('w',encoding='utf8',newline='') as f:
   w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
if __name__=='__main__':build(sys.argv[1])
