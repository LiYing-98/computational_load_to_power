"""Pre-score curves. No comparison tables or inspection package consumed."""
import warnings,os,json,hashlib
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib import font_manager as fm
from matplotlib import ft2font
import matplotlib.text as mt
import matplotlib.ticker as ticks
COLORS={'obs':'#132F44','F':'#9F6516','blocks':'#008679','matched':'#7855AD','S':'#008679',
        0:'#008679',60:'#4468BE',120:'#BF7E0A',300:'#BD3953'}
NAMES={'obs':'观测 K 窗均值','F':'全段常值','matched':'首块加平台','blocks':'顺序分块','S':'启动后主体',
       0:'年龄 0 秒',60:'60 秒',120:'120 秒',300:'300 秒'}
U=10**6
AGES=(0,60,120,300)
def draw(o,panels,lines,windows):
    families={f.name for f in fm.fontManager.ttflist}
    family=next(k for k in ['Microsoft YaHei','Noto Sans CJK SC','Source Han Sans CN','PingFang SC','SimHei'] if k in families)
    face=Path(fm.findfont(family,fallback_to_default=False))
    covered=set(ft2font.FT2Font(str(face)).get_charmap())
    plt.rcParams.update({'font.family':family,'axes.unicode_minus':False,'font.size':10,'axes.labelcolor':'#365065',
          'axes.titlecolor':COLORS['obs'],'text.color':COLORS['obs'],'axes.spines.top':False,'axes.spines.right':False,
          'axes.spines.left':False,'axes.spines.bottom':False,'xtick.color':'#435C70','ytick.color':'#435C70',
          'xtick.major.size':0,'ytick.major.size':0,'axes.axisbelow':True})
    out=o/'figures';out.mkdir(parents=True,exist_ok=True)
    checks=[]
    def lead(title,deck,items,height):
        fig.text(.055,1-.43/height,title,weight='bold',size=18)
        fig.text(.055,1-.75/height,deck,color='#486176',size=10.5)
        fig.legend([Line2D([],[],color=COLORS[i],lw=2.6 if i=='obs' else 1.8,ls='--'if i=='F'else '-')for i in items],
            [NAMES[i]for i in items],frameon=False,ncol=len(items),bbox_to_anchor=(.048,1-.87/height),loc='upper left')
    def show(name):
        fig.text(.055,.19/fig.get_figheight(),'来源  NLR、DOE、ALLIANCE 项目归档   /   本轮以 Step5 有效段、Step6 同窗观测和 Step7 锁定事件重建。浅色底纹为不足一刻钟的尾段。',color='#4E6579',size=9)
        with warnings.catch_warnings(record=True)as ws:
            warnings.simplefilter('always')
            fig.canvas.draw()
            unicode_chars={ord(c) for x in fig.findobj(mt.Text)for c in x.get_text()if ord(c)>127}
            missing=sorted(unicode_chars-covered)
            dest=out/(name+'.png');fig.savefig(dest,dpi=155)
        msgs=sorted({str(w.message)for w in ws if 'glyph' in str(w.message).lower()})
        assert not msgs and not missing,(msgs,missing)
        checks.append(dict(file='figures/'+dest.name,font=family,font_file=face.name,font_sha256=hashlib.sha256(face.read_bytes()).hexdigest(),
             distinct_non_ascii=len(unicode_chars),missing=missing,warnings=msgs,sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
        plt.close(fig)
    def plot(ax,j,keys,end=None,age=False,mode='event',lo=0,unit=60):
        obs=[x for x in panels if x['run_id']==j]
        vs=[x for x in windows if x['run_id']==j]
        ev=[x for x in lines if x['run_id']==j]
        tail=min(x['start_us']for x in vs if x['kind']=='tail')/U
        stop=max(x['end_us']for x in vs)/U if end is None else end
        if stop>tail:ax.axvspan(tail/unit,stop/unit,color='#F9EDD6',zorder=0)
        for key in keys:
            method,a=('S',key) if age else (key,0)
            segments=[]
            if mode=='event':
                for x in ev:
                    if (x['method'],x['age_s'])!=(method,a):continue
                    y=float(x['K_W']);left=float(x['start_us'])/U;right=float(x['end_us'])/U
                    segments.append([(left/unit,y),(right/unit,y)])
                segments=[[segments[i-1][-1],z[0]]+z if i and segments[i-1][-1][0]==z[0][0]else z for i,z in enumerate(segments)]
            else:
                lookup={x['start_us']:float(x['predicted_K_W'])for x in vs if (x['method'],x['age_s'])==(method,a)}
                for x in obs:
                    y=lookup[x['start_us']]
                    segments.append([(x['valid_start_us']/U/unit,y),(x['valid_end_us']/U/unit,y)])
            ax.add_collection(LineCollection(segments,colors=COLORS[key],linewidths=1.7,linestyles='--'if key=='F'else '-',zorder=3))
        ax.add_collection(LineCollection([[(x['valid_start_us']/U/unit,float(x['K_W'])),(x['valid_end_us']/U/unit,float(x['K_W']))]
             for x in obs],colors=COLORS['obs'],linewidths=2.4,zorder=4))
        ax.set_xlim(lo/unit,stop/unit)
        ax.autoscale_view(scalex=False,scaley=True)
        ax.margins(y=.13);ax.grid(axis='y',color='#DFE7EE',lw=.8)
        ax.xaxis.set_major_locator(ticks.MaxNLocator(6,integer=True));ax.yaxis.set_major_locator(ticks.MaxNLocator(5))
    for kind,keys,title in [('SD',['F','matched','blocks'],'扩散训练'),('LoRA',['F','S'],'LoRA 微调')]:
        seq=sorted({x['run_id']for x in windows if x['task']==kind})
        fig,axs=plt.subplots(6,2,figsize=(13.4,16.5));fig.subplots_adjust(top=.884,bottom=.068,hspace=.60,wspace=.20,left=.082,right=.96)
        lead(title+'  /  全记录逐窗对照','横轴为距记录起点的分钟，纵轴为每台 K（W）。预测也按共同有效微秒积分。观测与预测的缺段留白。',['obs',*keys],16.5)
        for ax,j in zip(axs.flat,seq):
            v=next(x for x in windows if x['run_id']==j)
            ax.set_title(f"{j}     {v['configuration']}  ·  {v['nodes']} 台    "+('取消' if v['terminal']=='CANCELLED'else '完成'),loc='left',size=11,weight='bold')
            plot(ax,j,keys,mode='means')
        axs.flat[-1].axis('off')
        axs.flat[-1].text(.06,.48,'计算范围为 GPU 与 CPU 代理之和。\\n相对起点未核实为真实开工。\\n仅有一格时，无法判定曲线形状。'.replace('\\n','\n'),transform=axs.flat[-1].transAxes,va='center',linespacing=1.7)
        show('hist_full_'+kind)
    keys=['F','matched','blocks'];fig,axs=plt.subplots(3,2,figsize=(13.5,10))
    fig.subplots_adjust(top=.795,bottom=.11,left=.085,right=.955,wspace=.20,hspace=.58)
    lead('SD  /  尾段和同一代表的两次八机预测','左图保留供体原始预测事件，右图按各窗共同有效秒重积分。深色横线仅表示有效支持上的观测均值，无法定位窗内瞬时峰。',['obs',*keys],10)
    for i,j in enumerate(['N10743005','N10742993','N10742995']):
        n=16 if i==0 else 8
        for d,a in enumerate(axs[i]):
            plot(a,j,keys,mode='event'if not d else 'means',lo=900 if d and i==0 else 0)
            if i:a.set_ylim(850 if not d else 1200,2810)
            elif d:a.set_ylim(1700,2450)
            a.set_title(j+f'    {n} 台    '+('原始相位' if not d else ('尾段放大' if not i else '共同刻钟及尾段')),loc='left',size=11,weight='bold')
            if not d:a.set_ylabel('K（W/台）')
            if i==2:a.set_xlabel('相对时间（分钟）')
    show('hist_tail')
    fig,axs=plt.subplots(2,2,figsize=(13.5,8.1))
    fig.subplots_adjust(top=.745,bottom=.143,left=.083,right=.952,wspace=.18,hspace=.52)
    lead('LoRA  /  仅移动预测起点','同一记录保持观测与供体不动。左侧为首刻钟内的预测事件，右侧为全记录逐窗均值。启动年龄为人为条件。',['obs',*AGES],8.1)
    for i,j in enumerate(['N10742834','N10742843']):
        for d,a in enumerate(axs[i]):
            plot(a,j,AGES,age=True,mode='means'if d else 'event',end=None if d else 900,unit=60 if d else 1)
            a.set_title(j+('     16 台' if i else '     4 台')+('    全段' if d else '    首刻钟放大'),loc='left',size=11,weight='bold')
            if not d:a.set_ylabel('K（W/台）')
            a.set_xlabel('相对时间（分钟）' if d else '相对时间（秒）')
    show('hist_clock')
    (o/'audit/hist_graphics.json').write_bytes((json.dumps(checks,ensure_ascii=False,indent=2)+'\n').encode())
