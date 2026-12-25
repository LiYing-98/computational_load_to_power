"""R01 exploratory atlas: exact source piece extrema, no event inference."""
from raw import *
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
import itertools
navy='#12314D';ink='#244260';blue='#367F9F';red='#B83634';gold='#E07811';plum='#662E81'
@lru_cache(None)
def font(n):
 return ImageFont.truetype(os.getenv('REV_FONT','C:/Windows/Fonts/msyh.ttc'),n)
def label(x,y,s,n=15,c=ink,an='la'):d.text((x,y),str(s),font=font(n),fill=c,anchor=an)
def segment(x,X,Y,W,H,a,b,f=1/4,top=800,avg=False,secs=False):
 # Intersect valid source pieces with pixel cells. Show min..max per pixel.
 ticks=np.linspace(a,b,W+1);centers=(ticks[:-1]+ticks[1:])/2
 def line(u,v,r,s,c,n=1):d.line((u,v,r,s),fill=c,width=n)
 for j in range(3):
  y=Y+H*j/2
  line(X,y,X+W,y,'#C8D8E6')
  label(X-6,y,'%g'%(top*(2-j)/2),12,ink,'rm')
 for j,t in enumerate(np.linspace(a,b,3)):
  xx=X+W*j/2
  line(xx,Y,xx,Y+H,'#DFE8F2')
  label(xx,Y+H+2,('%.1f'%(t if secs else t/60))+('s' if secs else 'm'),13,ink,['la','ma','ra'][j])
 def py(v):return Y+H-H*np.clip(v*f/top,0,1)
 i=max(0,np.searchsorted(x.e,a,'right')-1);j=min(len(x.w),np.searchsorted(x.e,b))
 ends=x.e[i:j+1];lo=np.maximum(ends[:-1],a);hi=np.minimum(ends[1:],b)
 z=x.p[i:j];k=x.slope[i:j];m=x.mid[i:j]
 left=z+k*(lo-m);right=z+k*(hi-m)
 ok=x.ok[i:j];xx=lambda t: X+(t-a)*W/(b-a)
 if j-i<W*3:
  for l,h,u,v in zip(lo[ok],hi[ok],py(left[ok]),py(right[ok])):line(xx(l),u,xx(h),v,blue,2)
 else:
  # Original knots and pixel boundaries together give exact range including crossing pieces.
  ix=(x.e.searchsorted(ticks,'right')-1).clip(0,len(x.w)-1)
  r=np.where((ticks<=x.end)&x.ok[ix],x.p[ix]+x.slope[ix]*(ticks-x.mid[ix]),np.nan)
  mn=np.fmin(r[:-1],r[1:]);mx=np.fmax(r[:-1],r[1:])
  pix=((lo-a)*(W/(b-a))).astype(int).clip(0,W-1)
  pix2=np.ceil((hi-a)*W/(b-a)).astype(int).clip(1,W)-1
  for idx,val in [(pix,left),(pix2,right)]:
   np.fmin.at(mn,idx[ok],val[ok]);np.fmax.at(mx,idx[ok],val[ok])
  for col,(u,v) in enumerate(zip(py(mn),py(mx))):
   if np.isfinite(u):line(X+col,u,X+col,v,blue)
 if avg:
  for step,color in [(60,gold),(900,plum)]:
   u=np.arange(0,x.end,step);v=np.minimum(u+step,x.end);wt,joules=x.sums(u,v)
   good=wt>1e-7
   for l,h,y in zip(u[good],v[good],py(joules[good]/wt[good])):line(xx(l),y,xx(h),y,color,2 if step==60 else 3)
 for l,h in zip(x.e[x.g0],x.e[x.g1]):
  if h>a and l<b:
   start=max(a,l);end=min(b,h)
   line(xx(start),Y-3,max(xx(start)+1,xx(end)),Y-3,red,3)
 if x.end<b:line(xx(x.end),Y,xx(x.end),Y+H,'#ABC3D1')
def header(fid,group,height,legend):
 global d,im
 im=Image.new('RGB',(1780,height),'white');d=ImageDraw.Draw(im)
 d.rectangle((0,0,1780,69),fill=navy)
 label(22,10,f'{fid}    /    {group}',23,'white')
 label(22,43,legend,16,'#D9EEFA')
def draw(runs,R,O):
 folder=O/'figures/atlas';folder.mkdir(exist_ok=True,parents=True)
 rows=[];links=['# 原始时序图集','','各行独立作业。蓝色为有效原始折线或逐像素范围，红标代表缺口。横轴按实际经过时间。秒窗不等于仪表刷新频率。','']
 for task in ['full','lora','qlora','LoRA','SD']:
  sample=sorted([r for r in runs if r['task']==task],key=lambda r:(int(r['cards']),r['hardware'],r['run_id']))
  s=sample[0]['source'];labeltask=s+'_'+task;links.extend(['## '+labeltask,''])
  for p in range(0,len(sample),5):
   sub=sample[p:p+5];fid=labeltask+'_%02d'%(p//5+1)
   header(fid,'全程（分）                                      固定放大（秒）                 前段                                  中段                                  后段',86+196*len(sub),
   'GPU 均摊 W/卡    ·    蓝  有效实测范围        橙  60 秒        紫  900 秒        红顶标  缺测       |       相对共同起点 0     Δ 为采样中位间距     X04 为压缩导出     均值只计有效秒')
   for j,r in enumerate(sub):
    key=r['run_id'];x=load(O,key,R);t=x.end;w=min(t,max(120,16*x.dt));y=80+j*196
    label(20,y,f"{key}      {r['hardware']}  ×  {r['cards']}      Δ {x.dt:.4f} s       记录 {t/60:.2f} min",17,navy)
    for level,l,h,left,width in [('full',0,t,54,660),('head',0,w,775,280),('middle',(t-w)/2,(t+w)/2,1120,280),('tail',t-w,t,1465,280)]:
     segment(x,left,y+38,width,116,l,h,avg=level=='full',secs=level!='full')
     rows.append([key,s,r['domain'],level,x.dt,fid,l,h,'figures/atlas/'+fid+'.png'])
   im.save(folder/(fid+'.png'));print(fid,flush=True)
   links.append(f"[{fid}]({fid}.png)　"+'、'.join(r['run_id'] for r in sub)+'\n')
  if s=='S01':
   fid='CROSS_'+task;T=6000 if task=='LoRA' else 25200
   header(fid,'跨规模同轴    /    左侧  W 每卡                                           右侧  kW 整组',95+len(sample)*96,
     'S01   ·   H100     经过分钟，从共同起点计     蓝线  有效原始包络     红标  缺测      各行左侧标注作业号、卡数与采样间距（秒）')
   for j,r in enumerate(sample):
    key=r['run_id'];x=load(O,key,R);y=83+j*96
    label(12,y+9,key,16);label(12,y+35,f"{r['cards']}卡  {x.dt:.3f}s",14)
    segment(x,196,y,735,60,0,T)
    segment(x,997,y,750,60,0,T,x.n/1000,48)
   im.save(folder/(fid+'.png'));links.append(f"[{fid} 跨规模]({fid}.png)\n")
 (folder/'README.md').write_text('\n'.join(links),encoding='utf8')
 (O/'results').mkdir(exist_ok=True)
 with (O/'results/view_index.csv').open('w',encoding='utf-8-sig',newline='') as fp:
  w=csv.writer(fp);w.writerow('run_id source domain level actual_dt_s figure_id start_s end_s evidence'.split());w.writerows(rows)
if __name__=='__main__':
 R,O=cli()
 with (R/'Training/step3/results/runs.csv').open(encoding='utf-8-sig',newline='') as fp:runs=list(csv.DictReader(fp))
 assert len(runs)==297 and sum(i['quality']=='PASS_LIMITED' for i in runs)==129
 draw([r for r in runs if r['quality']!='PASS_LIMITED'],R,O)
