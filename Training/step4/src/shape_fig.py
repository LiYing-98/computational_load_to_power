"""Draw four-card retrospective comparisons from exported numerical tables."""
from common4 import cli,graphics
import numpy as np
import pandas as pd
navy,blue,green,orange,clay,grey='#11374c','#3571a7','#007d72','#d47d25','#a84346','#6d8290'
def canvas(plt,title,note,w=11.5,h=7.6):
    fig,ax=plt.subplots(2,2,figsize=(w,h))
    fig.subplots_adjust(left=.084,right=.976,top=.83,bottom=.117,hspace=.50,wspace=.25)
    fig.text(.04,.947,title,size=18,weight='bold',va='center',color=navy)
    fig.text(.04,.889,note,size=10.5,color=grey)
    for a in ax.flat:a.grid(axis='x',visible=False)
    return fig,ax.flat
def save(plt,fig,o,name,text):
    fig.text(.045,.029,text,size=9,color=grey)
    fig.savefig(o/'figures'/('shape_'+name+'.png'),dpi=150,facecolor='white')
    plt.close(fig)
def stages(plt,O,S):
    z=pd.read_csv(S/'scores.csv')
    s=z[(z.business=='SD')&(z['slice']=='main')]
    f,ax=canvas(plt,'同一条扩散训练曲线，在不同尺度要保留什么？','S01 · 25 次 H100 作业  |  每节点四卡均值  |  每点为一次作业 MAE，横杠为可评作业的等权均值')
    methods=['F','A','G','L','E','P','PC']
    for a,d,label in zip(ax,[1,60,900,3600],['秒','分钟','刻钟','小时']):
        data=s[s.scale_s==d]
        h=data[data.method=='F'].dropna(subset=['mae_W'])
        a.set_title(label+'   /   '+str(len(h))+' 次，'+format(h.n_windows.sum(),',')+' 个合格窗',pad=10)
        ymax=0
        for i,m in enumerate(methods):
            col=[grey,blue,clay,orange,orange,green,green][i]
            x=data[data.method==m].mae_W.dropna().to_numpy()
            y=x.mean()
            a.scatter(i+np.linspace(-.19,.19,len(x)),x,c=col,s=14,alpha=.48,linewidths=0)
            a.plot([i-.28,i+.28],[y,y],c=col,lw=2.6)
            ymax=max(ymax,x.max())
        for i,m in enumerate(methods):
            a.text(i,1.105*ymax,f'{data[data.method==m].mae_W.mean():.1f}',ha='center',fontsize=9,weight='bold',
                   color=green if m in ['P','PC'] else navy)
        a.set_xticks(range(7),methods)
        a.set_ylabel('绝对误差均值（W）')
        a.set_ylim(0,1.22*ymax)
    save(plt,f,O,'scales','F 全窗常值    A 启动修正    G 全程方波    L 保长槽    E 分严格链    P 同时分段    PC 链内展开周期。无链等情形按实际回退。仅检验事后信息保留。')
def chains(plt,O,S):
    z=pd.read_csv(S/'chain_jobs.csv')
    z=z[z.business=='SD'].sort_values('run_id')
    f,ax=canvas(plt,'谷间时长接近，谷宽仍可相差数倍','S01 · 25 次扩散中 22 次有严格链  |  各作业先按链的周期数加权  |  同一位置对应同一作业  |  64 卡仅一条 3 周期链')
    for a,field,title,unit in zip(ax,['tL_s','tH_s','PH_W','chain_pct'],
                        ['谷内时长','谷间时长，含过渡','非谷功率','严格链覆盖'],
                        ['秒','秒','W / 节点四卡','占有效秒（%）']):
        a.set_title(title,pad=10)
        a.set_ylabel(unit)
        marks=[4,8,16,32,64]
        for i,n in enumerate(marks):
            g=z[z.cards==n];y=g[field].to_numpy()
            x=i+(np.linspace(-.18,.18,len(y)) if len(y)>1 else np.zeros(len(y)))
            a.scatter(x,y,c=[orange if v>5 else blue for v in g.tL_s],s=40,edgecolors='white',zorder=3,lw=.6)
            a.plot([i-.26,i+.26],np.repeat(np.median(y),2),c=navy,lw=1.3)
            if field=='tL_s':
                for x1,y1,k in zip(x,y,g.run_id):
                    if y1>5:
                        dx={'992':-.116,'993':.116}.get(k[-3:],0)
                        a.text(x1+dx,y1+.55,k[-3:],ha='center',size=8.4,color=clay)
            a.set_xticks(range(5),[str(j)+' 卡' for j in marks])
        a.set_xlim(-.53,4.54)
        if field=='tL_s':a.set_ylim(0,10.4)
        if field=='chain_pct':a.set_ylim(0,65)
    save(plt,f,O,'parameters','橙点为作业内平均谷宽超过 5 秒的记录。标签为作业号后三位，横线为各档中位数。严格链要求至少 3 个连续合格周期。非谷不等同于计算。')
def low(plt,O,S):
    d=pd.read_csv(S/'detail937.csv');w=pd.read_csv(S/'windows.csv')
    f,ax=canvas(plt,'最差分钟由长低台主导，短缺口会让它漏检','S01 · 扩散 short60 区域的局部替换诊断  |  区域外保留原曲线  |  每节点四卡  |  误差按实际有效时长积分')
    a,b,c,g=ax
    for panel,lo,hi,title in [(a,11700,11760,'A    N10742937  该段首个受影响分钟'),(b,11760,11880,'B    之后两分钟进入密集短谷')]:
        q=d[(d.start_s>=lo)&(d.end_s<=hi)]
        for col,color,label in [('actual_W',navy,'实测'),('s_F_W',orange,'整段均值'),('s_PC_W',green,'长台与周期')]:
            v=q[col].copy()
            v[q.valid_s<1e-8]=np.nan
            panel.stairs(v,np.r_[q.start_s,hi],baseline=None,color=color,lw=1.5 if col=='actual_W' else 1.2,
                        label=label,ls='--' if col=='s_PC_W' else '-')
        panel.set_title(title,pad=9);panel.set_ylabel('秒均值（W）')
        panel.set_xlabel('相对起点（秒）');panel.set_ylim(0,3520)
        panel.set_xlim(lo,hi);panel.set_xticks(np.linspace(lo,hi,5))
        panel.legend(ncol=3,frameon=False,fontsize=8.5,loc='upper right')
    for panel,k,t,title in [(c,'N10742937',11700,'C    937 · 首分钟辨出连续 43 秒低台'),(g,'N10742988',4740,'D    988 · 低台被缺口截为 5 片')]:
        q=w[(w.run_id==k)&(w.start_s==t)&(w.scale_s==60)].iloc[0]
        vals=np.abs(q[['s_F_W','s_L_W','s_P_W','s_PC_W','s_gapPC_W']].to_numpy(float)-q.actual_W)
        panel.bar(range(5),vals,color=[grey,orange,blue,green,clay],width=.69)
        panel.set_xticks(range(5),['整段均值','保长台','加链均值','展周期','缺口敏感'])
        panel.set_title(title,pad=9);panel.set_ylim(0,max(vals)*1.26);panel.set_ylabel('分钟绝对差（W）')
        for i,y in enumerate(vals):panel.text(i,y+max(vals)*.04,f'{y:.1f}',ha='center',size=9)
        panel.set_xlabel(f'[{t}, {t+60}) 秒  |  有效 {q.valid_s:.3f} 秒')
    save(plt,f,O,'low','缺口敏感为补充诊断。仅将相邻低段间 ≤0.5 秒且完全无效的缺口用于合并标签，仍逐段扣除缺测。A、B 展示秒均值，不推断逐板峰值。')
def x04(plt,O,S):
    w=pd.read_csv(S/'windows.csv')
    w=w[(w.scale_s==60)&w.eligible]
    h=pd.read_csv(S/'x04_B.csv')
    h=h[(h.run_id=='X04_083')&(h.origin_s==0)&(h['cov']==.95)]
    f,ax=canvas(plt,'QLoRA 案例 083 的固定方波在两个尺度上排序相反','X04 · H200 导出四卡，微批 8、累积 4、保存标签 4  |  两份记录的模型不同，缺实际保存时标  |  历史前半标定仅作条件检验')
    for a,k,title in zip(ax[:2],['X04_083','X04_014'],['083   /   Qwen2-72B-Instruct','014   /   Gemma-3-270M-IT']):
        q=w[w.run_id==k]
        a.plot((q.start_s+30)/60,q.actual_W,color=navy,lw=1.2,label='实测')
        a.plot((q.start_s+30)/60,q.PC_W,color=green,lw=1.1,ls='--',label='事后 PC（含回退）')
        a.set_title(title,pad=8);a.set_xlabel('记录时间（分钟）');a.set_ylabel('分钟均值（W）')
        a.set_ylim(200,1240);a.set_xlim(0,120);a.legend(frameon=False,loc='upper right',ncol=2,fontsize=9)
    for a,d in zip(ax[2:],[60,900]):
        q=h[h.scale_s==d].set_index('method')
        vals=q.loc[['M1','M2','phase1','phase2','phase3'],'mae_W'].to_numpy()
        a.bar(range(5),vals,color=[grey,green,orange,orange,orange],width=.69)
        a.set_xticks(range(5),['M1','M2','+ ¼ T','+ ½ T','+ ¾ T'])
        a.set_title('083 · 后半共同支持   /   '+('30 分钟' if d==60 else '2 个刻钟'),pad=8)
        a.set_ylim(0,max(vals)*1.26);a.set_ylabel('MAE（W）')
        for i,y in enumerate(vals):a.text(i,y+max(vals)*.04,f'{y:.2f}',ha='center',size=9)
        a.set_xlabel('主体常值、固定方波及其预设移相')
    save(plt,f,O,'x04','上排使用全记录重构，014 退回一次启动修正。下排重算历史 B，预先固定相位，无后半择优。每卡约 12 秒一个导出点，不足以排除短谷。')
if __name__=='__main__':
    R,O,_=cli();plt=graphics()
    for fn in (stages,chains,low,x04):fn(plt,O,O/'results/shape')
    print('shape_scales, shape_parameters, shape_low, shape_x04')

