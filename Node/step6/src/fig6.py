"""Render measured, retrospective, and hypothetical evidence separately."""
from base6 import *
os.environ['MPLCONFIGDIR']=str(R/'.runtime/mpl')
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt, font_manager
from matplotlib.ticker import MultipleLocator
import numpy as np
C='#126497';D='#093550';G='#008571';O='#c6542d';M='#435d70';L='#dce7ec'
def chart(n,title,note,h=5.6,left=.088,space=.28):
    f,ax=plt.subplots(1,n,figsize=(11.8,h),squeeze=False)
    f.subplots_adjust(left=left,right=.965,bottom=.175,top=.765,wspace=space)
    f.text(.039,.923,title,fontsize=17,weight='bold',color=D)
    f.text(.039,.855,note,color=M,fontsize=10.5)
    for a in ax[0]:
        a.grid(axis='y',lw=.7,color=L);a.set_axisbelow(True)
        a.tick_params(length=0,pad=6)
        for side in ['top','right','left']:a.spines[side].set_visible(False)
        a.spines['bottom'].set_color('#99afbc')
    return f,ax[0]
def build(out):
    for font in ('Microsoft YaHei','Noto Sans CJK SC','SimHei','PingFang SC'):
        if any(f.name==font for f in font_manager.fontManager.ttflist):break
    else:raise ValueError('请配置中文字体')
    plt.rcParams.update({'font.family':font,'axes.unicode_minus':False,'axes.titleweight':'bold','axes.labelcolor':D,'axes.titlecolor':D,'text.color':D,'xtick.color':M,'ytick.color':M,'axes.labelpad':7,'font.size':10,'axes.titlesize':11,'legend.fontsize':9,'legend.frameon':False})
    P=out/'results';F=out/'figures';idx=[]
    def done(name,f,data,note,links):
        write(F/'data'/(name+'.csv'),data)
        f.text(.04,.025,note,color=M,fontsize=9)
        f.savefig(F/(name+'.png'),dpi=160,metadata={'Software':'Node step6'})
        plt.close(f)
        idx.append(dict(figure=name+'.png',source='data/'+name+'.csv',input=links,rows=len(data),note=note))
    data=[x for x in rows(P/'gpu_pairs.csv') if x['level']=='L1']
    def pick(keys,r):return {k:r[k]for k in keys.split()}
    f,ax=chart(2,'01    预测满载功率的误差会带入目标功率','历史 X · L1 · B3 · 415 对，6 个模型。每点一对，重叠点未平移。虚线为预测值等于实测值。',h=6.55,left=.078,space=.21)
    for a,k,t in zip(ax,['g_comb_offline_W','g_cond_W'],['A2   预测参考功率 × 预测比值','A3   实测参考功率 × 预测比值']):
        a.plot([0,6600],[0,6600],'--',lw=1.1,color=M)
        for ok,co,ma,lab in [('True',C,'o','支持内 330'),('False',O,'x','支持外 85')]:
            sub=[r for r in data if r['api_returnable']==ok]
            a.scatter([float(r['P_point_total_W'])for r in sub],[float(r[k])for r in sub],s=19 if ma=='o' else 27,c=co,marker=ma,lw=.85,alpha=.57 if ma=='o' else .83,label=lab)
        a.set(xlim=(0,6600),ylim=(0,6600),aspect='equal',title=t,xlabel='实测 GPU 组功率（W）',ylabel='预测 GPU 组功率（W）')
        a.xaxis.set_major_locator(MultipleLocator(1500));a.yaxis.set_major_locator(MultipleLocator(1500))
        a.legend(loc='upper left')
    done('01_gpu',f,[pick('pair_id P_point_total_W g_comb_offline_W g_cond_W api_returnable',r)for r in data],'支持外仅展示离线输出。共享参考的点相互关联，不能按独立服务器计数。','gpu_pairs')
    f,ax=chart(3,'02    吞吐量低于参考值时，功率仍可超过参考值','历史 X · 实线按扫描点连接。蓝色为实测比，绿色为 B3 邻域内预测比，橙叉为接口无法返回的点。',space=.19,left=.08)
    curves=[]
    for a,i,t in zip(ax,['P0010','P0123','P0148'],['常规','回升','支持缺口']):
        sub=sorted([r for r in data if r['ref_paper_row_id']==i],key=lambda r:float(r['rho_request']))
        for r in sub:
            curves.append(dict(ref_id=i,pair_id=r['pair_id'],rho=r['rho_request'],k=r['k_power'],estimate=r['k_hat'] if yes(r['api_returnable'])else None,support=r['api_support_status']))
        curves.append(dict(ref_id=i,pair_id='',rho=1,k=1,estimate=1,support='backlogged_reference'))
        z=[q for q in curves if q['ref_id']==i];x=[float(r['rho'])for r in z]
        y=[float(r['k']) for r in z];yp=[float(r['estimate']) if r['estimate'] else np.nan for r in z]
        a.axhline(1,ls='--',lw=1,color=M)
        a.plot(x,y,'o-',color=C,lw=1.8,ms=5,label='实测 k')
        a.plot(x,yp,'s-',mfc='white',color=G,lw=1.5,ms=4.8,label='预测 k')
        a.scatter([b for b,c in zip(x,yp)if np.isnan(c)],[.72]*sum(np.isnan(yp)),marker='x',c=O,s=35)
        a.set(title=f'{i}   {t} · {len(sub)} 对',xlim=(0,1.04),ylim=(.68,1.29),xlabel='估计请求吞吐量比 ρ')
        a.set_xticks([0,.25,.5,.75,1],['0','0.25','0.5','0.75','1'])
    ax[0].set_ylabel('功率比 k（倍）')
    ax[0].legend(loc='upper left')
    done('02_rise',f,curves,'参考点 (1, 1) 由定义给出。橙叉只标注缺口所在的 ρ，不表示 k 数值。示例曲线不代表固定部署的外部到达率响应。','gpu_pairs')
    sub=[r for r in rows(P/'fixed_B.csv') if float(r['tau'])==.05]
    f,ax=chart(3,'03    同一台服务器的两套部署未必能共用一个 B','历史 X · S02 v2 · 整机误差容限 τ = 5%。绿色为非空区间，橙色虚线为相交失败时的缺口。',space=.22,left=.09)
    for a,i,t in zip(ax,['BWQ','BWG','pooled'],['BWQ · 5 档','BWG · 5 档','合并 · 10 档']):
        z=sorted([q for q in sub if q['group']==i],key=lambda q:float(q['alpha']))
        for j,q in enumerate(z):
            lo,hi=float(q['L_W']),float(q['U_W']);ok=lo<=hi;col=G if ok else O
            a.plot([j,j],[lo,hi],lw=5 if ok else 2,color=col,ls='-' if ok else '--',solid_capstyle='round')
            for v,mark in [(lo,'^'),(hi,'v')]:
                a.plot(j,v,marker=mark,color=col,ms=7)
                a.text(j,v+(5 if v==max(lo,hi)else -5),f'{v:.1f}',ha='center',va='bottom'if v==max(lo,hi)else'top',size=8.6,color=col)
        a.set(title=t,xlim=(-.47,3.47),ylim=(480,680),xlabel='假定 GPU 误差上界 α')
        a.set_xticks(range(4),['0%','3%','5%','10%'])
    ax[0].set_ylabel('固定非 GPU 合计 B（W）')
    done('03_fixed',f,[pick('group alpha tau L_W U_W gap_W feasible',q)for q in sub],'向上三角表示下界，向下三角表示上界。按原报名义值反推，同一常量须覆盖组内所有档位。α 为压力假设。','fixed_B')
    sub=[r for r in rows(P/'bw_summary.csv')if r['group']=='pooled'and r['region']=='all'and float(r['alpha'])==.03]
    f,ax=chart(3,'04    运行误差更小的方案，调档方向未必更可靠','历史 X · 两部署各自留出后合并。前两列为条件 MAE，末列为 α = 3% 时稳健同向数。',h=6.7,left=.17,space=.18)
    keys=['model','run_mae_W','change_mae_W','free_sign_hits','common_sign_hits','run_pass_count']
    for j,(a,t) in enumerate(zip(ax,['运行 · 10 档','变化 · 8 对','调档方向 · 8 对'])):
        a.grid(False);a.grid(axis='x',color=L)
        a.set_yticks(range(10),[r['model']for r in sub] if j==0 else ['']*10)
        a.set(ylim=(9.65,-.65),title=t)
        if j<2:
            v=[float(r[keys[j+1]])for r in sub];bars=a.barh(range(10),v,height=.53,color=C if j==0 else G)
            a.bar_label(bars,fmt='%.2f',padding=4,fontsize=9)
            a.set(xlim=(0,28),xlabel='平均绝对误差（W）')
        else:
            for y,r in enumerate(sub):a.plot([int(r[k])for k in keys[3:5]],[y,y],color=L,lw=2.5)
            for col,k,t,m in [(O,keys[3],'自由符号','o'),(D,keys[4],'共同偏差','s')]:
                a.scatter([int(r[k])for r in sub],range(10),marker=m,c=col,s=32,label=t,zorder=3)
            a.set(xlim=(-.2,8.5),xlabel='稳健命中（对）')
            a.set_xticks(range(0,9,2))
            a.legend(loc='lower left',bbox_to_anchor=(-.03,-.24),ncol=2,handletextpad=.1,columnspacing=.7)
            a.set_xlabel('')
    done('04_cost',f,[pick(' '.join(keys),r)for r in sub],'每个档或相邻对等权。运行及变化均给定原报全卡 G。右图按区间严格同号判定，每对仅计一次，未观测真实调节过程。','bw_summary')
    sub=[q for q in rows(P/'planning_scenarios.csv')if q['layout']=='all']
    f,ax=chart(2,'05    事前给定相对需求，按三档非 GPU 假设估算整机功率','规划 P · 两组既定部署，每组 6 档 ρ，假设参与组即实装全卡。图中为稳态情景，未验证整机精度。',space=.22)
    for a,i,t,lims in zip(ax,['P0010','P0123'],['P0010    B200 × 4','P0123    B200 × 1'],[(2650,4650),(500,2060)]):
        for b,c in zip([250,500,1000],[G,C,O]):
            z=[q for q in sub if q['ref_id']==i and int(q['B_W'])==b]
            x=[float(q['rho'])for q in z]
            a.plot(x,[float(q['N_W'])if q['N_W']else np.nan for q in z],'o-',color=c,lw=1.7,ms=5,label=f'B = {b} W')
        for q in z:
            if not q['N_W']:a.axvline(float(q['rho']),ymax=.84,ls=':',color=M);a.text(float(q['rho']),lims[0]+100,'缺',color=M,ha='center',backgroundcolor='white')
        a.set(title=t,xlim=(.04,1.06),ylim=lims,xlabel='事前需求比 ρ',ylabel='整机平均输入功率（W/台）')
        a.set_xticks(x);a.legend(loc='upper left',ncol=3,columnspacing=1,handlelength=1.2)
    done('05_plan',f,[pick('ref_id rho support G_W B_W N_W reason',q)for q in sub],'左右纵轴范围不同。缺口保留空值，连线仅辅助阅读。ρ = 1 表示指定的充分供应点，B 为压力假设，未使用目标机实测功率。','planning_scenarios')
    f,ax=chart(2,'06    净 IT 预算不变，B 可能改变可容纳的整台数','规划 P · 固定 ρ = 0.5，假设全卡，两个部署分别扫描 B。竖虚线为 10 kW 下指定台数的可行上限。',space=.22)
    scan=[]
    for a,i,t,m in zip(ax,['P0010','P0123'],['P0010    B200 × 4','P0123    B200 × 1'],[3,10]):
        q=next(d for d in sub if d['ref_id']==i and float(d['rho'])==.5)
        g=float(q['G_W']);limit=10000/m-g
        for budget,c in [(10,C),(30,G)]:
            x=list(range(200,1101));y=[int(1000*budget//(g+b))for b in x]
            scan.extend(dict(ref_id=i,rho=.5,G_W=g,B_W=b,budget_kW=budget,slots=s,target_10kW=m,B_max_10kW=limit,formal=False)for b,s in zip(x,y))
            a.step(x,y,where='post',lw=2,color=c,label=f'{budget} kW')
            for b in (250,500,1000):
                v=y[b-200];a.plot(b,v,'o',color=c,ms=4);a.text(b,v+.03*max(y),str(v),ha='center',va='bottom',color=c)
        a.axvline(limit,ymax=.84,ls='--',color=O)
        a.set(xlim=(190,1110),ylim=(0,1.28*max(y)),title=t,xlabel='假设 B（W/台）',ylabel='同型运行节点（台）')
        a.text(.02,.92,f'{m} 台上限 {limit:.2f} W',transform=a.transAxes,color=O,fontsize=10)
        a.legend(loc='upper right');a.set_xticks([250,500,750,1000])
    done('06_capacity',f,scan,'按 1 W 步长扫描，标注三档假设。稳态平均台数向下取整，配电峰值、冗余、突发负荷及制冷另行校核。','planning_scenarios|capacity_thresholds')
    write(F/'index.csv',idx)
