"""Extract original printed columns using PDFium. No archived results used here."""
from base import *
import re,pypdfium2 as pdf
from decimal import Decimal as D
vin=R/'Node/step3/.runtime/hwrev/N03.pdf'
lat=R/'Node/step5/.runtime/raw/cooling'
def get(p,h,pp):
 assert sha(p)==h
 with pdf.PdfDocument(p) as d:
  page=d[pp-1];return page.get_textpage().get_text_range().splitlines()
def main():
 rr=[]
 for pg in [11,12]:
  lines=get(vin,'05925cf384a9f404f5f697907d29499acbc0197a3ef4e4419aa15bd6ec496383',pg)
  cells=[l.split()[-3:] for l in lines if 'Avg. Exec. time' in l or 'Avg. power draw' in l]
  assert len(cells)==7 and any('Results from 10 runs' in l for l in lines)
  for k,(sec,n,c,*g) in zip([1,2,4],zip(*cells)):
   rr.append(['VIN',f'Table {pg-10} p{pg}',('plain' if pg==11 else 'mixed')+str(k),'Xception' if pg==11 else 'ep.D.x+Xception','vinnana',10,k,4,n,'|'.join(g),c,sec,0 if pg==11 else 8*k])
 n,c,g=[s.split()[-1] for s in lines if s.startswith('Sum of') and 'idle power draw' in s]
 rr.insert(0,['VIN','Table 3 p12','idle','idle','vinnana','',0,4,n,g,c,'',''])
 models=['Mistral-7B-v0.3','Llama-3.1-8B','Mistral-Nemo-Base-2407','Gemma-2-27B','Qwen2.5-32B','X-CLIP','EVL','Vita-CLIP']
 for pg in [6,7]:
  lines=get(lat,'f6f8be0bb695dab9224ac7bc50ecf64c361bd1d858c0572dd3062fe6b3cfffa6',pg)
  c=[l for l in lines if re.search(r'(?:Liquid|Air)-Cooled [\d.]+% /',l)]
  assert len(c)==(10 if pg==6 else 6)
  for i,l in enumerate(c):
   sec,util,g,n,tf=l.split()[-5:]
   assert ('Liquid-' if i%2==0 else 'Air-')+'Cooled' in l
   model=models[i//2+(0 if pg==6 else 5)]
   rr.append(['S02','Table '+('I p6' if pg==6 else 'II p7'),model,'LLM_QLoRA' if pg==6 else 'VLM_DDP','CMA' if i%2 else 'CML','',8,8,n,g,'',sec,''])
 cols='family report_locator condition group host repeats active_cards installed_cards source_N_W gpu_values_or_total source_C_W nominal_s extra_processes'.split()
 table('audit/paper_columns.csv',[dict(zip(cols,x,strict=True)) for x in rr])
 save('audit/paper_sources.json',dict(pdfium=str(pdf.PYPDFIUM_INFO),vin=sha(vin),latif=sha(lat),pages={'VIN':[11,12],'S02':[6,7]},reader='pypdfium2, table column order checked from PDF page renders'))
 print('original conditions',len(rr))
if __name__=='__main__':main()
