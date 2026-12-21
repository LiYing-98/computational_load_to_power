"""Plot only keyed output tables. Matched axes, explicit missing values and sample counts."""
import os,math
from pathlib import Path
import csv
def draw(out):
    root=Path(__file__).resolve().parents[1]
    os.environ['MPLCONFIGDIR']=str(root/'.runtime'/'mpl')
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    from matplotlib import font_manager as fm
    from matplotlib.lines import Line2D
    font=next((s for s in ['Microsoft YaHei','Noto Sans CJK SC','SimHei','PingFang SC'] if s in set(fm.get_font_names())),None)
    if not font:raise RuntimeError('需中文字体 Microsoft YaHei、思源黑体或等价字体')
    ink='#152F48';muted='#4A6378';teal='#007D79';rust='#BF4C16';blue='#3E64A6';grid='#DBE5EB'
    plt.rcParams.update({'font.family':font,'font.size':11,'text.color':ink,'axes.labelcolor':ink,
        'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':grid,'xtick.color':muted,
        'ytick.color':muted,'axes.unicode_minus':False,'xtick.major.size':0,'ytick.major.size':0})
    directory=out/'figures';directory.mkdir()
    def data(name):
        with (out/(name+'.csv')).open(encoding='utf-8-sig')as f:return list(csv.DictReader(f))
    def top(title,subtitle,foot,size=(12,7.2)):
        fig=plt.figure(figsize=size,facecolor='white')
        fig.text(.045,.93,title,fontsize=19,weight='bold')
        fig.text(.045,.87,subtitle,fontsize=11.5,color=muted)
        fig.text(.045,.033,foot,color=muted,fontsize=10)
        return fig
    def save(fig,name):
        fig.savefig(directory/(name+'.png'),dpi=180);plt.close(fig)
    pairs=[r for r in data('direction_detail')if r['supported']=='True']
    assert len(pairs)==330
    fig=top('改用实测参考功率后，Maverick 的高估明显收窄',
        'L1 同一批 330 对  /  每点为一个历史配对  /  两图均用 B3 比值，虚线表示预测与实测相等',
        '数据来自 direction_detail.csv。85 对不受支持，未入图。A3 需要实测参考值，仅用于诊断。')
    m=max(float(r[k])for r in pairs for k in ['actual_W','A2_W','A3_W'])
    stop=math.ceil(m/1000)
    for i,title in enumerate(['A2   预测参考 × B3','A3   实测参考 × B3']):
        ax=fig.add_axes([.075+.465*i,.188,.395,.605])
        ax.set(xlim=(0,stop),ylim=(0,stop),aspect='equal',xlabel='目标实测 GPU 组功率（kW）',ylabel='预测 GPU 组功率（kW）')
        ax.grid(color=grid,lw=.6);ax.set_axisbelow(True)
        ax.plot([0,stop],[0,stop],'--',color=muted,lw=1)
        ax.set_title(title,pad=8,fontsize=13,weight='bold',loc='left')
        for mav,c in [(False,teal),(True,rust)]:
            subset=[r for r in pairs if ('Maverick'in r['model_id'])==mav]
            ax.scatter([float(r['actual_W'])/1000 for r in subset],[float(r['A3_W' if i else 'A2_W'])/1000 for r in subset],
                s=28,alpha=.68,c=c,lw=.35,edgecolors='white',label=('Maverick'if mav else '其他模型')+f'（{len(subset)} 对）')
        if i==0:fig.legend(*ax.get_legend_handles_labels(),ncol=2,loc='center',bbox_to_anchor=(.5,.091),frameon=False)
    save(fig,'gpu')
    rows=[r for r in data('b_budget') if r['group']=='pooled']
    fig=top('运行功率达标，仍可能判反变化方向',
        'S02 单机两部署分别留出后合并  /  运行 10 档，方向 8 对  /  数值为使全部留出项满足条件的 GPU 误差界',
        '数据来自 b_budget.csv。运行允许等于界值，方向必须严格小于界值。× 表示零扰动已失配。三栏横轴刻度不同。',(13,7.4))
    for i,(field,title,xmax,c) in enumerate([('run_cap','运行  ·  5% 整机容差',4.42,teal),('free_sup','方向  ·  任意符号',.31,rust),('common_sup','方向  ·  共同偏差',137,blue)]):
        ax=fig.add_axes([.145+.289*i,.145,.253,.63])
        ax.set_xlim(0,xmax);ax.set_ylim(9.55,-.55);ax.set_yticks(range(10),[r['model'] if i==0 else ''for r in rows])
        ax.set_title(title,loc='left',weight='bold',fontsize=12,pad=13)
        ax.set_xlabel('相对误差界（%）')
        ax.grid(axis='y',color=grid,linewidth=.6);ax.set_axisbelow(True)
        if i==0:ax.axvline(3,color=muted,lw=.9,ls='--')
        for j,r in enumerate(rows):
            if r[field]:
                v=float(r[field])*100
                ax.plot([0,v],[j,j],lw=2,c=c)
                ax.scatter(v,j,s=46,facecolors=c if i==0 else 'white',edgecolors=c,linewidth=1.7,zorder=3)
                ax.text(v+.036*xmax,j,f'{v:.3f}' if i!=2 else f'{v:.2f}',va='center',fontsize=10)
            else:
                assert r[field.split('_')[0]+'_status']=='mismatch_at_zero'
                ax.text(.033*xmax,j,'×  零扰动已失配',color='#9D362B',va='center',fontsize=10)
    save(fig,'budget')
    cap=data('capacity')
    fig=top('只替换 GPU 功率，台数判断也会改变',
        '每组 330 对、88 个目标  /  B 为每台假设的非 GPU 功率  /  两侧采用相同 B 和相同净 IT 平均功率预算',
        '数据来自 capacity.csv 与 capacity_detail.csv。多、少相对于代入实测 GPU 功率后的台数。历史变化率不代表项目超载概率。',(13,7.1))
    ax=fig.add_axes([.156,.237,.42,.529]);right=fig.add_axes([.65,.237,.309,.529])
    for a,t in [(ax,'预测可放台数的差异（配对数）'),(right,'台数变化率（%）')]:
        a.set_title(t,loc='left',weight='bold',pad=16,fontsize=13)
        a.set_ylim(5.57,-.57);a.axhline(2.5,color=grid,lw=1)
        a.spines['left'].set_visible(False)
    ax.set_xlim(0,330);ax.set_xticks([0,55,110,165,220,275,330])
    ax.set_yticks(range(6),[f"{int(r['budget_W'])//1000} kW   /   {int(r['B_W']):,} W  "for r in cap])
    left=[0]*6
    for k,c,label in [('pred_more',rust,'多放'),('equal','#DAE5EC','相同'),('pred_less',teal,'少放')]:
        values=[int(r[k])for r in cap]
        ax.barh(range(6),values,height=.61,left=left,color=c,label=label)
        for j,v in enumerate(values):
            ax.text(left[j]+v/2,j,str(v),ha='center',va='center',color=ink if k=='equal'else 'white',weight='bold');left[j]+=v
    right.set_xlim(0,100);right.set_yticks([]);right.grid(axis='x',color=grid,lw=.7)
    for k,c,dx,label in [('changed_pct_pair',blue,-.16,'逐对等权'),('changed_pct_target_equal',teal,.16,'目标等权')]:
        v=[float(r[k])for r in cap]
        right.scatter(v,[j+dx for j in range(6)],s=52,c=c,label=label,zorder=3)
        for j,t in enumerate(v):right.text(t+2.6,j+dx,f'{t:.1f}',color=c,va='center',fontsize=10)
    for a,n in [(ax,3),(right,2)]:a.legend(loc='upper center',bbox_to_anchor=(.5,-.104),frameon=False,ncol=n)
    save(fig,'capacity')
