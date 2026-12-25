from raw import *
import atlas as g
from baseline import sha,put,rows,now
Z=Path(__file__).resolve().parents[1]
def more(R,O):
 r={i['run_id']:i for i in rows(R/'Training/step3/results/runs.csv')}
 extra=[]
 for name,windows in [('S01', [('N10742795',1200,1320),('N10742933',2040,2160),('N10742981',1200,1320),('N10742992',1200,1440),('N10742993',3100,3340),('N10742982',2500,2620),('N10743001',1380,1620),('N10743005',1200,1440)]),('X04',[('X04_036',850,1050),('X04_001',2010,2250),('X04_065',60,190),('X04_009',4359.3,4598.5),('X04_118',3370,3740),('X04_002',4200,4500)])]:
  fid='EXTRA_'+name;fn='figures/atlas/'+fid+'.png'
  g.header(fid,'补看局部   /   GPU 均摊 W 每卡',90+len(windows)//2*242,'原始有效线段    ·    每行标出作业号、卡数、采样间距与经过秒数    ·    红色顶标为缺口    ·    相对共同起点')
  for j,(key,l,h) in enumerate(windows):
   x=load(O,key,R);assert h<=x.end
   k=65+880*(j%2);y=88+242*(j//2)
   g.label(k,y,f"{key}    {r[key]['task']}     {r[key]['hardware']} × {4*x.n}      Δ {x.dt:.4f} s",19)
   g.segment(x,k,y+44,780,151,l,h,secs=True)
   extra.append(dict(run_id=key,source=name,domain=r[key]['domain'],level='extra',actual_dt_s=x.dt,figure_id=fid,start_s=l,end_s=h,evidence=fn))
  g.im.save(O/fn)
 return extra
def collect(R,O,extra):
 records=rows(O/'results/view_index.csv')
 eyes={}
 for n in ['full','lora','qlora','s01','extra']:
  for row in (Z/('audit/eyes_'+n+'.txt')).read_text(encoding='utf-8-sig').splitlines():
   if not row.strip():continue
   k,*v=row.strip().split('|')
   assert (k,n=='extra') not in eyes
   eyes[k,n=='extra']=v
 assert len(eyes)==168+len(extra)
 path=O/'results/observations.csv'
 with path.open('w',encoding='utf-8-sig',newline='') as fp:
  w=csv.DictWriter(fp,fieldnames='run_id source domain level actual_dt_s figure_id start_s end_s selection_rule viewed_state visible_pattern alternative interpretation_limit evidence'.split());w.writeheader()
  for t in records+extra:
   flag=t['level']=='extra';u=eyes[t['run_id'],flag]
   j=0 if flag else ['full','head','middle','tail'].index(t['level'])
   w.writerow(dict(t,selection_rule=u[2] if flag else ('全程' if j==0 else '预定等宽前中后'),viewed_state='实际查看',visible_pattern=u[j],alternative=u[1] if flag else u[4],interpretation_limit='已知样本探索。'+('共同掩码，不作活动标注' if t['source']=='S01' else '压缩导出，不可排除采样间波动')))
 files=[path,O/'results/view_index.csv',*sorted((O/'figures/atlas').glob('*.png'))]
 if O==Z:
  assert not (Z/'audit/observation_lock.json').exists()
  files.extend(sorted((Z/'audit').glob('eyes*.txt'))+[Z/'audit/view_plan.md'])
  put(Z/'audit/observation_lock.json',dict(time=now(),records=len(records)+len(extra),objects=168,cross='CROSS_LoRA、CROSS_SD 两页目视。LoRA高档时长缩减幅度收窄，扩散同卡不同段形，整组与单卡高度走势不同。',sha256={p.relative_to(Z).as_posix():sha(p) for p in files}))
if __name__=='__main__':
 R,O=cli();e=more(R,O)
 if (Z/'audit/eyes_extra.txt').exists():collect(R,O,e)
