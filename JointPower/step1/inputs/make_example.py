"""From untouched fixed inputs make a one-case study with one supported demand change."""
from pathlib import Path
import csv,json,hashlib,shutil,sys
STEP=Path(__file__).resolve().parents[1]
SOURCE=STEP/'sources/execution/JointPower_step1/data'

def rows(name):
    with (SOURCE/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def put(path,records):
    with path.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(records[0]));w.writeheader();w.writerows(records)
def make(dest):
    dest.mkdir(parents=True,exist_ok=False)
    for f in ('layout.json','profile_grid.csv','site.json','train_base.json','weather.csv'):
        shutil.copyfile(SOURCE/f,dest/f)
    put(dest/'cases.csv',[r for r in rows('cases.csv') if r['case_id']=='E3'])
    put(dest/'train_states.csv',[r for r in rows('train_states.csv') if r['schedule']=='base'])
    d=rows('demand.csv')
    if d[0]['A']!='0.25':raise ValueError('unexpected input')
    d[0]['A']='0.50'
    put(dest/'demand.csv',d)
    print(dest,'E3 only. A at local midnight 0.25 -> 0.50')
if __name__=='__main__':make(Path(sys.argv[1]))
