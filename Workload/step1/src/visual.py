"""Draw reproducible PNGs from exported source tables with Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from functools import lru_cache
from statistics import median
from datetime import datetime
import os
import numpy as np
from .common import load,save
navy='#17334D'
teal='#007C77'
blue='#2E60A4'
orange='#BE5222'
muted='#496277'
gray='#D6E1E7'
colors=[blue,teal,orange]
labels=['仅在线','在线 + 20% 批量','在线 + 90% 批量']

@lru_cache(None)
def font(px,bold=False):
    path=os.environ.get('WORKLOAD_FONT_BOLD' if bold else 'WORKLOAD_FONT') or ('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc')
    return ImageFont.truetype(path,px)

class Page:
    def __init__(self,title,sub,tag):
        self.img=Image.new('RGB',(1800,1110),'white')
        self.draw=ImageDraw.Draw(self.img)
        self.draw.rectangle((0,0,1800,10),fill=teal)
        self.txt(75,50,'算电协同     /     年度算力业务研究      +      STEP 1',22,teal,True)
        self.txt(1725,50,tag,23,muted,True,'rm')
        self.txt(75,113,title,46,navy,True)
        self.txt(77,175,sub,26,muted)
    def txt(self,x,y,s,size=24,color=navy,b=False,anchor='lm'):
        self.draw.text((x,y),str(s),font=font(size,b),fill=color,anchor=anchor)
    def ln(self,pts,color=gray,w=2):
        self.draw.line(pts,fill=color,width=w,joint='curve')
    def key(self,y):
        for x,col,s in zip([145,505,955],colors,labels):
            self.ln([(x,y),(x+55,y)],col,7)
            self.txt(x+72,y,s,25,col,True)
    def finish(self,path,foot):
        self.ln([(75,1027),(1725,1027)])
        self.txt(76,1067,foot,20,muted)
        self.img.save(path)
    def axis(self,top,height,ticks,ymax,percent=True,l=151,r=1710):
        for v in ticks:
            y=top+(1-v/ymax)*height
            self.ln([(l,y),(r,y)])
            self.txt(l-15,y,f'{v:.0%}' if percent else f'{v:g}',21,muted,False,'rm')
    def lines(self,top,height,ys,ymax,cols,l=151,r=1710,width=5):
        for vs,col in zip(ys,cols):
            xx=np.linspace(l,r,len(vs))
            self.ln([(a,top+height-height*b/ymax) for a,b in zip(xx,vs)],col,width)

def render(out):
    p=out/'results/proposed'
    d=out/'figures/inference'
    d.mkdir(parents=True,exist_ok=True)
    src=load(p/'source_curve.csv')
    z=np.array([int(x['count']) for x in src]).reshape(7,168)
    q=np.array([float(x['relative']) for x in src]).reshape(7,168)
    days=[r['start_day'] for r in load(p/'source_weeks.csv')]
    plot=Page('七个历史周都保留日内起伏，周峰从 287 次到 446 次',
        '上图为每小时会话提交次数，下图将每周除以各自峰值。横轴为源周相对星期，未赋予真实公历日期。','01    /    历史周')
    for j,s in enumerate('一二三四五六日'):
        x=175+j*216
        plot.txt(x+108,248,'周'+s,24,navy,True,'mm')
        plot.ln([(x,270),(x,976)],gray,1)
    for i in range(7):
        plot.txt(153,289+41*i,'第'+days[i]+'日起',20,muted,False,'rm')
        for j,v in enumerate(z[i]):
            a=(v/z.max())**.72
            c=tuple(round((1-a)*x+a*y) for x,y in zip((239,246,247),(0,96,105)))
            plot.draw.rectangle((175+9*j,270+41*i,183+9*j,307+41*i),fill=c)
    plot.txt(175,603,'各周相对峰值',23,navy,True)
    plot.txt(1687,603,'浅色为低到达量，深色为高到达量。每格 1 小时。',21,muted,False,'rm')
    plot.axis(665,301,[0,.5,1],1,True,175,1687)
    plot.lines(665,301,q,1,[blue,orange,'#5C6E7A',teal,'#AB7291','#558658','#664B95'],175,1687,3)
    for i,s in enumerate(days):
        col=[blue,orange,'#5C6E7A',teal,'#AB7291','#558658','#664B95'][i]
        plot.txt(565+i*160,637,'起日 '+s,19,col,True)
    plot.finish(d/'01_weeks.png','图源  results/proposed/source_curve.csv   ·   BurstGPT Conversation，7 × 168 小时。归一化仅表示相对到达强度。')
    sets=[load(p/f'weekly_b{b}_n1/hourly.csv') for b in ['00','20','90']]
    curves=np.array([[float(r['rho_exec']) for r in a] for a in sets])
    ordered=np.sort(curves,axis=1)[:,::-1]
    save(p/'duration_curve.csv',(dict(rank=j+1,only_online=v[0],beta20=v[1],beta90=v[2]) for j,v in enumerate(ordered.T)))
    filled=int(((curves[0]<0.1)&(curves[1]>=0.1)).sum())
    plot=Page(f'批量到达强度 20% 时，全年 {filled:,} 个在线低谷小时均获填补',
          '按每条曲线各自的执行比例从高到低排序。情景固定为 1 个同质实例，在线峰值 90%，完成期限 24 小时。','02    /    负荷持续曲线')
    plot.key(240)
    plot.axis(301,455,[0,.2,.4,.6,.8,1],1)
    plot.lines(301,455,ordered,1,colors,width=6)
    for v in [1,2000,4000,6000,8000,8760]:
        plot.txt(151+(v-1)*1559/8759,789,f'{v:,}',22,muted,False,'mm')
    plot.txt(930,835,'按执行比例排序的小时序号',22,muted,False,'mm')
    for i,vs in enumerate(curves):
        x=110+i*554
        plot.txt(x,890,labels[i],24,colors[i],True)
        plot.txt(x,949,f'均值 {vs.mean():.4%}   满载 {sum(vs==1):,} 小时',25,navy,True)
    plot.finish(d/'02_duration.png','图源  results/proposed/duration_curve.csv   ·   纵轴为实际完成量占能力比例。低谷含零需求和正且低于 10% 的小时。满载不能说明全部需求已经满足。')
    work=[i for i in range(0,8760,24) if datetime.fromisoformat(sets[0][i]['time_beijing']).weekday()<5]
    agg=[curves[0,i:i+24].sum() for i in work]
    wd=min(work,key=lambda i:abs(curves[0,i:i+24].sum()-median(agg)))
    # Most visible jump between sampled weeks. Use a symmetric window.
    border=max(range(120,8760,168),key=lambda j:abs(curves[0,j]-curves[0,j-1]))
    busy=np.array([float(r['queue_end']) for r in sets[1]])
    peak=int(busy.argmax())
    plot=Page('低谷可直接承接批量任务，达到上限后由后续时段消化',
        '工作日按周一至周五定义，选取在线日总量最接近中位数的一天。跨周段取在线比例跳变最大的周界。','03    /    小时曲线')
    plot.key(231)
    selection=[]
    for k,(name,a,b) in enumerate([('典型工作日',wd,wd+24),('跨周变化',border-24,border+24)]):
        top=344+369*k
        plot.txt(151,top-49,name+'    '+sets[0][a]['time_beijing'][:13]+' 时起，连续 '+str(b-a)+' 小时',24,navy,True)
        plot.axis(top,220,[0,.5,1],1)
        if k:
            x=151+(border-a)*1559/(b-a)
            plot.ln([(x,top),(x,top+220)],'#9BAABA',3)
            plot.txt(x+10,top-25,'周一零时',19,muted)
        for i in range(a,b):
            selection.append(dict(segment=name,time=sets[0][i]['time_beijing'],hour=i,online=curves[0,i],
                                   beta20=curves[1,i],beta90=curves[2,i],queue20=busy[i],queue90=sets[2][i]['queue_end']))
        for vs,col in zip(curves,colors):
            pts=[]
            for j,v in enumerate(vs[a:b]):
                pts.extend([(151+(j+off)*1559/(b-a),top+220*(1-v)) for off in (0,1)])
            plot.ln(pts,col,5)
        for j in range(a,b,4 if not k else 8):
            plot.txt(151+(j-a)*1559/(b-a),top+254,sets[0][j]['time_beijing'][5:13]+'时',20,muted,False,'mm')
    plot.finish(d/'03_profiles.png','图源  results/proposed/figure_hours.csv   ·   北京时间，2025 年。每段保持 1 小时。满负荷时执行比例为 100%。')
    plot=Page('高批量强度下的满载伴随持续积压和超期',
        '各图纵轴独立。队列按等效满负荷实例小时计量。峰值积压取每小时完成服务后的余额。','04    /    队列压力')
    for k,(name,a,b,vs,ymax,ticks,col) in enumerate([
        ('20% 批量   ·   最大积压前后 48 小时',peak-24,peak+24,busy,.16,[0,.04,.08,.12,.16],teal),
        ('90% 批量   ·   年初 72 小时',0,72,np.array([float(r['queue_end']) for r in sets[2]]),24,[0,6,12,18,24],orange)]):
        top=304+410*k
        plot.txt(151,top-55,name,26,col,True)
        plot.txt(1710,top-55,'峰段最高 '+f'{max(vs[a:b]):.4f} 实例小时',22,muted,False,'rm')
        plot.axis(top,225,ticks,ymax,False)
        for j in range(a,b):
            x=151+(j-a)*1559/(b-a)
            if vs[j]>0:
                plot.draw.rectangle((x+1,top+225*(1-vs[j]/ymax),x+1559/(b-a)-2,top+225),fill=col)
            if (j-a)%(int((b-a)/6))==0:
                plot.txt(x,top+259,sets[0][j]['time_beijing'][5:13]+'时',20,muted,False,'mm')
            selection.append(dict(segment=name,time=sets[0][j]['time_beijing'],hour=j,online=curves[0,j],beta20=curves[1,j],
                beta90=curves[2,j],queue20=busy[j],queue90=sets[2][j]['queue_end']))
    plot.finish(d/'04_backlog.png','图源  results/proposed/figure_hours.csv   ·   2025 年北京时，固定 1 实例。超期量从队列移出，期末未清余额单独结转。')
    save(p/'figure_hours.csv',selection)
