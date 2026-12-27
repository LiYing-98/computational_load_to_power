from plots import *
def coverage():
    s=df('results/support.csv').set_index('scope').loc[['single_SD','double_SD','double_LoRA','multi_SD','multi_LoRA']]
    f,axs=plt.subplots(1,3,figsize=(12.4,5.7),sharey=True);f.subplots_adjust(left=.174,right=.96,top=.74,bottom=.20,wspace=.17)
    for i,(lab,y,c)in enumerate([('作业刻钟','job_q',blue),('按台展开刻钟','host_q',teal),('连续四窗小时','job_h4q',amber)]):
        ax=axs[i];xx=np.arange(4,-1,-1)
        ax.barh(xx,s[y],height=.51,color=c);ax.set_yticks(xx,['单机扩散   5 次','双机扩散   6 次','双机 LoRA   5 次','跨机扩散   14 次','跨机 LoRA   16 次'])
        ax.set_xlim(0,s[y].max()*1.22)
        ax.set_title(lab+'   '+f'{s[y].sum():,}',fontsize=11.6,weight='bold',loc='left')
        for j,(val,v)in enumerate(zip(s[y],xx)):ax.text(val+s[y].max()*.034,v,f'{val}',va='center',weight='bold',color=c)
        ax.axhline(1.5,ls='--',lw=.8,color=gray)
    draw(f,'F12','Kestrel    ·    46 个父作业已命中，全部进线仍缺证','前 3 行是首查 16 次。候选刻钟需名义 900 秒且共同有效至少 855 秒。取消状态的已测片段保留，未推算完整工期。','实测全卡与 CPU 代理的共同覆盖    /    表计合格的作业刻钟 0 / 334，主机刻钟 0 / 1,013，累计能量 0 / 46。')
def long():
    t=df('results/eagle_shape.csv');t=t[(t.author_final=='all')&(t.paired_windows=='all')&(t.scale_s==900)]
    f,axs=plt.subplots(1,2,figsize=(12.4,6.05),sharey=True);f.subplots_adjust(left=.165,right=.964,bottom=.20,top=.70,wspace=.15)
    for a,col,title in zip(axs,['mean_Bstar_peak_miss_W','mean_Nstar_peak_miss_W'],['差额峰值减段均值','在观测 N* 首峰窗的低估量']):
        for cl,offset,color in [('L',.17,blue),('Z',-.17,teal)]:
            s=t[t.clock==cl].set_index('scope').loc[['all','span_lt1','span_1to6','span_ge24','continuous_ge24']].dropna(subset=[col])
            y=np.arange(len(s)-1,-1,-1)
            a.barh(y+offset,s[col],height=.3,color=color,label=cl)
            for p,v in zip(y,s[col]):a.text(v+.45,p+offset,f'{v:.1f}',va='center',fontsize=9.4,color=color)
        a.set_yticks(y,[name+'  '+str(nn)for name,nn in zip(['全部','跨度 < 1 h','1 至 < 6 h','跨度 ≥ 24 h','连续 ≥ 24 h'],s.records)])
        a.set_xlim(0,max(t[col])*1.24);a.set_xlabel('逐记录等权（W）');a.set_title(title,loc='left',weight='bold',fontsize=11)
    f.legend(*axs[0].get_legend_handles_labels(),loc='upper right',bbox_to_anchor=(.966,.848),ncol=2,frameon=False)
    draw(f,'F13','长时诊断的漏峰量更大，连续 24 小时只见一个关联组','* 快照时钟未裁决。右图保留逐窗 G*，用本段差额均值替代 B*，对第一处 N* 峰窗只计低估量。非独立预测得分。','Eagle 共同刻钟    /    仅纳入至少两窗的记录。左列为条数，末行为子集。6 至 24 小时之间、48 小时及以上无记录。')
def levels():
    t=df('results/paper_summary.csv');s=t[t.split=='hold_task_pair']
    f,(a,b)=plt.subplots(1,2,figsize=(12.6,5.85));f.subplots_adjust(left=.118,right=.96,top=.725,bottom=.197,wspace=.3)
    yy=np.arange(3,-1,-1)
    for key,dy,c,lab in [('mean',.23,blue,'均值'),('median',0,teal,'中位数'),('nominal_seconds',-.23,amber,'表列秒权')]:
        z=s[s.estimator==key].set_index('information').loc[['common','business','machine','machine_business']]
        a.barh(yy+dy,z.cell_abs_mean_W,height=.21,color=c,label=lab)
        b.barh(yy+dy,z.worst_cell_W,height=.21,color=c)
        for ax,col in [(a,'cell_abs_mean_W'),(b,'worst_cell_W')]:
            for p,v in zip(yy,z[col]):ax.text(v+8,p+dy,f'{v:.0f}',va='center',fontsize=9,color=c)
    for ax,col,lab in [(a,'cell_abs_mean_W','工况平均绝差'),(b,'worst_cell_W','最差工况绝差')]:
        ax.set_yticks(yy,['不分组','按业务','按机器','机器与业务'])
        ax.set_title(lab,loc='left',fontsize=11,weight='bold')
        ax.set_xlim(0,s[col].max()*1.19);ax.set_xlabel('含 CPU 的差额 B（W）')
    f.legend(*a.get_legend_handles_labels(),frameon=False,bbox_to_anchor=(.965,.858),ncol=3,loc='upper right')
    draw(f,'F14','分机器可降低平均绝差，也可能放大最差工况误差','来源    Latif 等表 I–II。表列秒权不保证等于真实有效秒权。只衡量同源工况表可压缩性，未形成新盲测。','两台八卡机共 16 个工况    /    每次同时删除两机同一任务。测试行等权，组内候选按图例汇总。')
def timing():
    d=read(O/'plans/responses/transition.json')['original']
    f,(a,b)=plt.subplots(2,1,sharex=True,figsize=(12.4,6.3),gridspec_kw={'height_ratios':[.83,1.17]})
    f.subplots_adjust(left=.113,right=.956,top=.76,bottom=.192,hspace=.22)
    for k,v in [('a',1),('b',0)]:
        q=[u for u in d['ledger']if u['host']==k]
        for u in q:
            lo=(u['start_s']-86400)/60;hi=(u['end_s']-86400)/60
            a.barh(v,hi-lo,left=lo,color={'j1':blue,'j2':teal,'j3':blue,None:'#F5D8CB'}[u['job']],height=.7)
        for job in dict.fromkeys(u['job'] for u in q):
            logs=[v0 for v0 in q if v0['job']==job]
            center=((min(m['start_s']for m in logs)+max(m['end_s']for m in logs))/2-86400)/60
            a.text(center,v,{'j1':'扩散','j2':'双机 LoRA','j3':'扩散',None:'未报'}[job],va='center',ha='center',color=red if job is None else 'white',fontsize=10)
    a.set(yticks=[0,1],yticklabels=['主机 B','主机 A'])
    for u in d['grid']:
        x=(u['start_s']-86400)/60;y=(u['end_s']-86400)/60
        b.hlines(u['known_kW'],x,y,colors=blue,lw=3)
        b.text((x+y)/2,u['known_kW']+.28,f"{u['known_kW']:.3f} kW",ha='center',fontsize=9.5,weight='bold',color=blue)
    for ax in (a,b):
        ax.set_xlim(-5,30.5041666667);ax.axvline(0,color=red,ls='--')
        for m in [10,25]:ax.axvline(m,color=gray,ls=':',lw=.8)
    b.set(ylim=(0,6.37),ylabel='分项均值（kW）',xlabel='相对午夜（分钟）    ·    虚线为午夜，点线为从计划起点划分的 900 秒网格')
    draw(f,'F15','跨日换机按实际交集计分项，未报时段保持未知',f"总跨度 2,130.25 秒    /    已知分项合计 {d['known_kWh']:.5f} kWh，整机功率未知 {d['unknown_node_h']:.5f} 节点小时。末窗保留 330.25 秒。",'每段每台 CPU 与其余项只记一次。下图为全体在册机器的可计分项之和，完整机器小计为 0，整机合计空缺。')
if __name__=='__main__':coverage();long();levels();timing()
