"""Full-resolution plots. Input summaries are never fed to a prediction."""
from pathlib import Path
import json,csv,sys,os
H=Path(__file__).resolve().parent;N=H.parent;D=H/'tables';F=H/'figures'
os.environ['MPLCONFIGDIR']=str(N/'local/mpl')
for d in [F,D]:d.mkdir(exist_ok=True)
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt, numpy as np
from matplotlib.font_manager import fontManager,FontProperties
font=Path(os.environ.get('JP_FONT',Path(os.environ.get('WINDIR','.'))/'Fonts/msyh.ttc'))
fontManager.addfont(str(font))
mpl.rcParams.update({'font.family':FontProperties(fname=str(font)).get_name(),'font.size':10,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#ccd7de','ytick.major.size':0,'xtick.major.size':2,'axes.labelcolor':'#17324a','text.color':'#17324a','xtick.color':'#324b63','ytick.color':'#324b63','path.simplify':False})
navy='#153857';teal='#008a88';gold='#cf7923';red='#ba493c'
def rows(p):
    with p.open(encoding='utf-8-sig') as f:yield from csv.DictReader(f)
def read(p):return json.loads(p.read_bytes())
def save(path,rs):
    with (D/path).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
def fig(name,title,label,plots,size=(10,4.45)):
    f,ax=plt.subplots(1,plots,figsize=size,squeeze=False)
    f.subplots_adjust(left=.085,right=.972,wspace=.24,top=.796,bottom=.2)
    f.text(.024,.912,title,size=15,weight='bold');f.text(.975,.917,label,ha='right',size=10,color=teal)
    f.text(.024,.027,'规划情景   /   北京时间 UTC+8   /   有效覆盖 100%   /   无缺测',color='#536d80',size=8)
    for a in ax[0]:
        a.grid(axis='y',alpha=.20);a.set_axisbelow(True)
    return f,*ax[0]
def finish(f,name):
    f.savefig(F/(name+'.png'),dpi=190,facecolor='white');plt.close(f)
def plot(c):
    d=N/'results'/c/'base';z=read(d/'summary.json');label=c+'  /  '+z['start'][:4]
    assert z['energy_complete']
    hr=np.array([float(x['center_kWh'])/1000 for x in rows(d/'hour.csv')])
    qr=np.array([float(x['center_kWh'])/250 for x in rows(d/'quarter.csv')])
    months=list(rows(d/'month.csv'));u=np.arange(1,13);starts=np.cumsum([0]+[int(v['duration_s'])//3600 for v in months[:-1]])
    f,a=fig(c,'全年小时平均入口功率',label,1,(10,3.48))
    a.plot(hr,lw=.36,color=teal);a.scatter(hr.argmax(),hr.max(),s=17,color=red,zorder=3)
    a.set(xticks=starts,xticklabels=[str(i)+'月' for i in u],xlim=(0,len(hr)),ylabel='MW')
    a.set_ylim(0,max(hr)*1.10)
    finish(f,c+'_hours')
    f,a=fig(c,'分月入口电量与构成',label,1,(10,3.8))
    bottom=np.zeros(12)
    for k,l,color in zip(['server','shared','cooling','aux','loss'],['服务器','共享 IT','制冷','辅助','供配电损耗'],[navy,'#7abcc2',teal,'#daa758',red]):
        w=np.array([float(m[k+'_kWh'])/1e6 for m in months])
        a.bar(u,w,bottom=bottom,width=.63,color=color,label=l);bottom+=w
    a.set(xticks=u,xticklabels=[str(i)+'月' for i in u],ylabel='GWh',ylim=(0,max(bottom)*1.22))
    a.legend(ncol=5,loc='upper center',frameon=False,fontsize=9)
    finish(f,c+'_months')
    f,a,b=fig(c,'刻钟负荷持续曲线与冬夏周内变化',label,2,(10,3.8))
    vals=np.sort(qr)[::-1]
    save(c+'_duration.csv',[dict(rank=j+1,elapsed_h=(j+1)/4,MW=v) for j,v in enumerate(vals)])
    a.plot(np.arange(1,len(vals)+1)/4,vals,color=navy,lw=1.5);a.set(ylabel='MW',xlabel='达到或超过该功率的小时数',xlim=(0,len(hr)))
    for m,col in [(1,teal),(7,gold)]:
        i=starts[m-1]+14*24;b.plot(np.arange(168),hr[i:i+168],lw=1,color=col,label=f'{m} 月 15—21 日')
    b.set(xlabel='代表周累计小时',ylabel='MW',xlim=(0,168),xticks=range(0,169,24));b.legend(loc='upper right',frameon=False,ncol=2,fontsize=8)
    b.set_ylim(0,max(hr)*1.26);finish(f,c+'_duration')
    bands=read(d/'training.json')['statistics']
    z=[dict(N=int(k[2:]),**v) for k,v in bands.items() if k.startswith('N=')]
    z.sort(key=lambda x:x['N']);save(c+'_bands.csv',z)
    f,a,b=fig(c,'训练卡时分布与限功前后训练 GPU 电量',label,2,(10,3.9))
    ix=[r['N'] for r in z]
    a.bar(np.arange(len(ix)),[r['card_s']/36e8 for r in z],color=[teal if i<=64 else gold for i in ix])
    a.set(xticks=[i for i,x in enumerate(ix) if x in [8,32,64,128,256,384,512,768,1024]],xticklabels=[x for x in ix if x in [8,32,64,128,256,384,512,768,1024]],xlabel='作业总卡数（按档排列）',ylabel='百万卡时')
    a.axvline(sum(i<=64 for i in ix)-.5,ls='--',lw=.85,c=red)
    sets=[read(d.parent/k/'summary.json') for k in ('low','base','high')]
    for i,(k,l,col) in enumerate([('train_pre_kWh','限功前',gold),('train_gpu_kWh','逐卡限功后',teal)]):
        ys=[r[k]/1e6 for r in sets]
        b.bar(np.arange(3)+.36*(i-.5),ys,width=.345,label=l,color=col)
        for j,y in enumerate(ys):b.text(j+.36*(i-.5),y*1.02,f'{y:.2f}',size=8,ha='center')
    b.set(xticks=range(3),xticklabels=['下调 10%','主情景','上调 10%'],ylabel='GWh',ylim=(0,sets[2]['train_pre_kWh']/1e6*1.27))
    b.legend(frameon=False,ncol=2,fontsize=9);finish(f,c+'_bands')
def cross():
    f,*axs=fig('C','两次跨作业切换的入口功率','C  /  2027',2,(10,3.8))
    for i,(a,k) in enumerate(zip(axs,[116,236])):
        z=list(rows(N/f'audit/cross/window{k}.csv'));x=int(z[0]['seconds']);v=[float(r['center']) for r in z]
        a.stairs(v,[0,x,900],baseline=None,color=navy,lw=2)
        a.set(xlim=(0,900),xticks=[0,x,900],ylim=(11.8,16.8),ylabel='kW',xlabel=z[0]['start'][5:16].replace('T',' ')+' 起算秒数')
        a.axvline(x,color=gold,lw=1,ls='--')
        a.text(.48,.87,f"{z[0]['job']}  {x}s    →    {z[1]['job']}  {900-x}s",transform=a.transAxes,ha='center')
    finish(f,'C_events')
if __name__=='__main__':
    cross()
    for c in sys.argv[1:] or 'AB':plot(c)

