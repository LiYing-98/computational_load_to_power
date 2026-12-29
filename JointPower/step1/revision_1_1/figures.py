"""Rebuild the plotted data and PNGs from actual calls. No fitted or interpolated output here."""
from inventory import *
import sys, argparse, tempfile
def render(src,dest,cache):
    os.environ['MPLCONFIGDIR']=cache
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt,font_manager
    import numpy as np
    for f in ['C:/Windows/Fonts/msyh.ttc','C:/Windows/Fonts/Deng.ttf','/System/Library/Fonts/PingFang.ttc','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc']:
        if Path(f).is_file():
            font_manager.fontManager.addfont(f)
            plt.rcParams['font.family']=font_manager.FontProperties(fname=f).get_name()
            break
    plt.rcParams.update({'font.size':11,'axes.unicode_minus':False,'axes.spines.right':False,'axes.spines.top':False,
                         'axes.spines.left':False,'axes.edgecolor':'#a9b6be','axes.labelcolor':'#213b54','axes.labelpad':8,
                         'xtick.color':'#365369','ytick.color':'#365369','ytick.major.size':0,'xtick.major.size':3,
                         'text.color':'#142f46','legend.frameon':False,'lines.solid_capstyle':'round'})
    teal,blue,orange,ink='#077b74','#304f93','#c55c1d','#15334d'
    def axis(a):
        a.grid(axis='y',lw=.75,color='#d7e2ea')
        a.set_axisbelow(True)
        a.tick_params(axis='y',pad=8)
    def header(title,subtitle):
        fig.text(.087,.94,title,fontsize=20,weight='bold')
        fig.text(.088,.893,subtitle,color='#49667b',fontsize=11)
    dest=local(dest)
    dest.mkdir(parents=True,exist_ok=False)
    points=rows(src/'evidence/probes/curves.csv')
    fig,axs=plt.subplots(2,1,figsize=(11.5,8.3),gridspec_kw={'hspace':.48,'top':.77,'bottom':.14,'left':.09,'right':.965})
    header('相同执行比例下，两种部署的功率响应不同','每个标记对应一次请求值，折线仅连接采样点。阴影区间按各自部署的模型返回值划分。')
    for ax,key,title in zip(axs,['P0010','P0123'],['P0010    每实例 4 张 B200','P0123    每实例 1 张 B200']):
        data=sorted([r for r in points if r['ref_id']==key],key=lambda r:float(r['rho']))
        x,old,new=[np.array([float(r[k]) for r in data]) for k in ['rho','old_group_W','new_group_W']]
        x*=100
        a,b=100*float(data[0]['rho_min']),100*float(data[0]['rho_max'])
        ax.axvspan(0,a,color='#faebd8',zorder=-2)
        ax.axvspan(b,100,color='#e6ebf6',zorder=-2)
        ax.plot(x,old,lw=2.6,ls='--',c=orange,label='旧规划',zorder=3)
        ax.plot(x,new,lw=1.25,marker='o',markersize=2.5,c=teal,label='连续接口',zorder=4)
        sparse=[i for i,r in enumerate(data) if r['original_support_status']=='sparse_rho_neighbourhood']
        ax.scatter(x[sparse],new[sparse],marker='o',s=19,c='white',edgecolors=teal,zorder=5,label='原稀疏区直算')
        ax.scatter([100],[new[-1]],marker='D',s=44,c=blue,zorder=6,clip_on=False,label='满载参考')
        axis(ax)
        ax.set_xticks(range(0,101,10))
        ax.set_xlim(0,100)
        ax.margins(y=.18)
        ax.set_title(title,loc='left',fontsize=12.5,weight='bold',pad=11)
        ax.set_title(f'低端代理至 {a:.4f}%  ·  直接预测至 {b:.4f}%  ·  随后末段衔接',loc='right',fontsize=10.5,pad=11,color='#466077')
        ax.set_ylabel('卡组功率（W）')
        ix=np.argmin(abs(x-(47.3 if key=='P0010' else 90)))
        ax.annotate(f'{x[ix]:g}%    {new[ix]:,.2f} W',xy=(x[ix],new[ix]),xytext=(-95,42) if key=='P0010' else (-168,-22),
                    textcoords='offset points',arrowprops={'color':ink,'arrowstyle':'->','lw':1.05},color=ink,
                    bbox=dict(boxstyle='round,pad=.2',fc='white',ec='none',alpha=.92))
    axs[-1].set_xlabel('实际执行比例（%）')
    fig.legend(*axs[0].get_legend_handles_labels(),loc='center',bbox_to_anchor=(.51,.846),ncol=4)
    fig.text(.09,.025,'零点表示仍部署时的最低有效点代理。下限本身直接预测，满载采用 L1 参考。模型响应未经现场验证。',fontsize=10,color='#49667b')
    fig.savefig(dest/'curves.png',dpi=175)
    plt.close(fig)
    old,new=[rows(src/'results'/k/'mixed/windows_15min.csv') for k in ['legacy','new_A']]
    values=[]
    for a,b in zip(old,new,strict=True):
        assert a['start']==b['start'] and a['duration_s']==b['duration_s']=='900'
        line={'start':a['start'],'duration_s':900}
        for k in ['infer_gpu','server','it','cooling','other_aux','supply_loss','center']:
            v,w=float(a[k+'_kW']),float(b[k+'_kW'])
            line['old_'+k+'_kW']=v
            line['new_'+k+'_kW']=w
            line['delta_'+k+'_W']=(w-v)*1000
        values.append(line)
    table(dest/'mixed_15min.csv',values)
    x=np.arange(97)*.25
    fig,(top,mid,down)=plt.subplots(3,1,figsize=(11.5,8.3),gridspec_kw={'height_ratios':[1.15,1.1,.54],'hspace':.4,'top':.8,'bottom':.14,'left':.095,'right':.96})
    header('混合日入口变化集中在六个小时','上图为新版自然刻钟平均功率。下两图按同一时窗相减，差值单位为 W，正值表示新版较高。')
    for ax in [top,mid,down]:
        axis(ax)
        ax.set_xlim(0,24)
        ax.set_xticks(range(0,25,2))
        ax.set_xticklabels([f'{i:02d}:00' for i in range(0,25,2)],fontsize=9.5)
    for k,label,c in [('center','中心入口',ink),('it','IT',teal),('cooling','制冷',blue)]:
        top.stairs([r['new_'+k+'_kW'] for r in values],x,baseline=None,lw=2,color=c,label=label)
    top.legend(loc='upper left',ncol=3)
    top.set_ylabel('平均功率（kW）')
    top.set_ylim(0,48)
    peak=max(r['new_center_kW'] for r in values)
    top.annotate(f'12:00 同峰  {peak:.3f} kW',xy=(12.12,peak),xytext=(14.6,40),arrowprops={'arrowstyle':'->','color':ink})
    for ax in (mid,down):
        ax.axhline(0,color='#94a8b7',lw=1)
        for k,label,c,ls in [('center','入口差值',orange,'-'),('infer_gpu','推理 GPU 差值',teal,'--')]:
            ax.stairs([r['delta_'+k+'_W'] for r in values],x,baseline=None,lw=2,color=c,label=label,ls=ls)
    mid.set_ylabel('新版减旧版（W）')
    mid.set_ylim(-39,6)
    mid.legend(loc='lower center',ncol=2)
    for hour in [5,17]:
        y=values[hour*4]['delta_center_W']
        mid.text(hour+.5,y-3.7,f'{y:.2f} W',color=orange,ha='center',fontsize=10.5)
    down.set_ylabel('正值放大（W）')
    down.set_ylim(0,3)
    for hour in [4,8,16,20]:
        y=values[hour*4]['delta_center_W']
        down.text(hour+.5,y+.25,f'+{y:.2f}',color=orange,ha='center',fontsize=10)
    down.set_xlabel('北京时间（刻钟起点）')
    fig.text(.095,.025,'合成日  ·  6 台主机  ·  96 个刻钟  ·  负差见中图，底图仅展开正值范围。',color='#49667b',fontsize=10)
    fig.savefig(dest/'mixed.png',dpi=175)
    plt.close(fig)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=N)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(dir=N) as td:render(a.source,a.out,td)
