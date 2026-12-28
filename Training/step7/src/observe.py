"""First look. Plot archived time support, no scoring."""
from study import *
import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10})
f,o=args()
r=o/'results'
jobs=rows(r/'workload.csv');base=f/'step6/exp_2'
by={i['case_id']:i for i in jobs}
ms=collections.defaultdict(list)
for m in rows(f/'step5/results/meter/masks.csv'):
    if m['mask']=='joint':ms[m['run_id']].append((int(m['start_us']),int(m['end_us'])))
data=[]
for v in rows(base/'audit/quarter.csv'):
    j=v['run_id'];a=int(v['start_us']);b=a+int(v['nominal_us'])
    for l,u in ms[j]:
        if u<=a or l>=b:continue
        data.append(dict(run_id=j,configuration=by[j]['configuration'],i=v['i'],start_us=max(l,a),end_us=min(u,b),status=v['status'],
                   G_W=v['G_W_per_node'],Cp_W=v['C_proxy_W_per_node'],K_W=D(v['G_W_per_node'])+D(v['C_proxy_W_per_node'])))
save(r/'observation_support.csv',data)
fig,ax=plt.subplots(3,1,figsize=(12.6,8.5));fig.subplots_adjust(top=.865,bottom=.112,hspace=.75,left=.095,right=.82)
fig.text(.04,.945,'记录起点对齐后，同档训练的负荷轨迹仍有差异',fontsize=18,color='#113345',weight='bold')
fig.text(.04,.902,'横线为每个有效区间所在刻钟或短尾的单台分项均值。空白代表无共同支持，不插值。',color='#47596b')
for axis,c in zip(ax,['LoRA-02','SD-02','SD-08']):
    js=[v['case_id']for v in jobs if v['configuration']==c]
    for j,color in zip(js,['#284c9a','#109687','#b84c13','#814291','#a98606','#313744']):
        ds=[v for v in data if v['run_id']==j]
        axis.hlines([float(t['K_W'])for t in ds],[t['start_us']/6e7 for t in ds],[t['end_us']/6e7 for t in ds],lw=2,color=color,label=j)
    axis.set_title(c+'   /   '+str(len(js))+' 次作业'+('，均为取消前记录' if c=='LoRA-02' else ''),loc='left',weight='bold',fontsize=11)
    axis.set_ylabel('每台 K（W）');axis.set_xlim(left=0);axis.grid(alpha=.16);axis.spines[['top','right']].set_visible(False)
    axis.legend(loc='center left',bbox_to_anchor=(1.01,.5),frameon=False,fontsize=9)
ax[-1].set_xlabel('自记录起点的相对时间（分钟）')
fig.text(.04,.025,'S01 归档观测  ·  K = G + Cp，后者为每台 CPU 代理。刻钟不能分辨 300 秒以内的启动细节。',fontsize=10,color='#435568')
fig.savefig(o/'figures/observation.png',dpi=160)
print(len(data))
