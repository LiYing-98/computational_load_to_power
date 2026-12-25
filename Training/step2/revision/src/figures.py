"""Reproduce all Chinese figures and their numeric data from source tables."""
from baseline import S,Z,rows,save
from pathlib import Path
import argparse,os
ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=Z);ap.add_argument('--font',default=os.environ.get('REVISION_FONT','C:/Windows/Fonts/msyh.ttc'));opt=ap.parse_args()
O=opt.out.resolve();D=O/'figures';D.mkdir(exist_ok=True,parents=True)
os.environ['MPLCONFIGDIR']=str(Z/'.runtime/mpl')
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.colors import LinearSegmentedColormap
fm.fontManager.addfont(opt.font)
ink='#152e42';muted='#435f71';teal='#007e78';blue='#296896';orange='#c14b19';grey='#a6b7be';grid='#dce6eb'
mpl.rcParams.update({'font.family':fm.FontProperties(fname=opt.font).get_name(),'font.size':10.5,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'text.color':ink,'axes.labelcolor':muted,'xtick.color':muted,'ytick.color':muted,'xtick.major.size':0,'ytick.major.size':0,'svg.hashsalt':'training-revision','svg.fonttype':'path','axes.axisbelow':True,'axes.titleweight':'bold'})
def read(f):return rows(O/'results'/(f+'.csv'))
def start(i,title,subtitle,h=8):
 fig=plt.figure(figsize=(14,h),facecolor='white')
 fig.text(.054,.93,'0'+str(i),color=teal,size=21,weight='bold',va='center')
 fig.text(.105,.93,title,weight='bold',size=19,va='center')
 fig.text(.055,.862,subtitle,color=muted,size=11.5)
 return fig
register=[]
def done(f,n,desc,a,src,note):
 name=f'F{n:02d}'
 f.text(.055,.036,note,fontsize=10.1,color=muted)
 for ext in ['png','svg']:
  f.savefig(D/(name+'.'+ext),dpi=160,metadata={'Date':None} if ext=='svg' else {'Software':'Matplotlib'})
 plt.close(f);save(D/(name+'.csv'),a)
 register.append(dict(figure=name,topic=desc,data='figures/'+name+'.csv',source=src,rows=len(a),unit_note=note,redraw='src/figures.py'))
# Use all native complete minute bins, not the matched subset of Z03.
minutes=[r for r in rows(S/'nlr/bins.csv') if r['scale_s']=='60' and r['origin_s']=='0' and r['kept']=='True' and r['representation']=='whole']
cm=LinearSegmentedColormap.from_list('deep',['#b84218','#f0a968','#f7eac7','#a6d9c7','#197e83','#103e63'])
cm.set_bad('#edf2f4')
f=start(1,'共同观测起点之后，LoRA 的低功率分钟集中在前段','S01  ·  每行一次作业，每格一个完整分钟，按卡数与运行键排列。两列时间轴长度不同，颜色共用同一功率标尺。',9)
mdata=[]
for x,task,title in [(.125,'LoRA','LoRA   /   21 次作业'),(.59,'SD','扩散   /   25 次作业')]:
 ax=f.add_axes([x,.22,.365,.55]);q=[r for r in minutes if r['task']==task]
 keys=sorted({(int(r['n'])*4,r['run_id']) for r in q});nn=max(int(float(r['bin_start_s'])/60) for r in q)+1
 gridw=np.full((len(keys),nn),np.nan)
 for r in q:
  g=int(r['n'])*4;j=keys.index((g,r['run_id']));t=int(float(r['bin_start_s'])/60);assert np.isnan(gridw[j,t])
  gridw[j,t]=float(r['actual_W'])
  mdata.append(dict(task=task,row=j+1,run_id=r['run_id'],cards=g,minute_start=t,W=gridw[j,t],valid_s=r['valid_s']))
 im=ax.imshow(gridw,aspect='auto',cmap=cm,vmin=250,vmax=2650,interpolation='nearest',extent=[0,nn,len(keys),0])
 ax.set_yticks(np.arange(len(keys))+.5,[k[-4:] for g,k in keys],fontsize=8)
 for g in sorted(set(k[0] for k in keys)):
  ids=[j for j,k in enumerate(keys) if k[0]==g]
  ax.axhline(ids[0],color='white',lw=2.1)
  ax.text(-.138,np.mean(ids)+.5,str(g)+' 卡',transform=ax.get_yaxis_transform(),ha='right',va='center',fontsize=10,color=teal,weight='bold')
 ax.set_xlabel('相对起点的分钟数');ax.set_title(title,loc='left',pad=12)
 ax.set_xticks(np.arange(0,nn,15 if task=='LoRA' else 60))
 ax.axvline(5,ls=(0,(2,2)),color='#332d25',lw=1)
cb=f.colorbar(im,cax=f.add_axes([.305,.111,.40,.017]),orientation='horizontal',ticks=[250,650,1050,1450,1850,2250,2650])
f.text(.721,.112,'W / 节点四卡均摊',size=10,color=muted)
done(f,1,'逐作业分钟功率',mdata,'../nlr/bins.csv','行标为作业号末四位。虚线为 5 分钟，灰白为未纳入的区间。每分钟有效时间至少 95%，按有效秒计量；不代表整机输入。')
f=start(2,'最长低谷的组间差异对短缺口高度敏感','S01  ·  21 次 LoRA 作业，低谷阈值为各自全窗时间加权功率中位数的一半。柱高为同规模作业均值。')
a=[r for r in read('z12/event_groups') if r['split']=='absolute' and r['rule']=='relative' and r['gpu_count']!='all' and r['task']=='LoRA']
b=[r for r in read('z12/position_groups') if r['rule']=='relative' and r['gpu_count']!='all' and r['task']=='LoRA']
d=[]
for g in ['8','16','32','64']:
 q={r['join']:r for r in a if r['gpu_count']==g};v={r['split']:r for r in b if r['gpu_count']==g}
 d.append(dict(cards=g,jobs=q['strict']['jobs'],**{k:float(q[k]['longest_s']) for k in ['strict','gap021','gap050']},**{k:float(v[k]['middle_s']) for k in ['fraction','absolute']}))
def bars(ax,series,limit,ttl,lab):
 x=np.arange(len(d));w=.81/len(series)
 ax.set_ylim(0,limit);ax.set_xticks(x,[str(r['cards'])+' 卡' for r in d]);ax.grid(axis='y',color=grid)
 for j,(k,name,c) in enumerate(series):
  v=[r[k] for r in d];rect=ax.bar(x+w*(j-(len(series)-1)/2),v,width=w*.93,color=c,label=name)
  ax.bar_label(rect,fmt='%.1f',padding=4,color=c,fontsize=8.8)
 ax.set_title(ttl,loc='left',pad=42,size=13)
 ax.legend(frameon=False,ncols=len(series),loc='lower left',bbox_to_anchor=(-.026,1.006),fontsize=9.5)
 ax.set_ylabel(lab)
bars(f.add_axes([.09,.19,.411,.50]),[('strict','严格断开',blue),('gap021','≤ 0.21 秒','#697e90'),('gap050','≤ 0.50 秒',teal)],305,'最长片段或候选事件','最长有效时长均值（秒）')
bars(f.add_axes([.59,.19,.365,.50]),[('fraction','中间 80%',orange),('absolute','去首 300 秒和末 60 秒',teal)],max(max(x['fraction'],x['absolute']) for x in d)*1.25,'两种中段定义下的低谷秒数','中段累计深谷均值（秒）')
done(f,2,'低谷时长与位置敏感性',d,'results/z12/event_groups.csv | results/z12/position_groups.csv','8、16、32、64 卡分别有 5、5、6、5 次作业。合记须跨完整无效间隙，间隙不补时长或电量。柱上数值按 0.1 秒显示。')
f=start(3,'长低谷对分钟误差的改善更普遍','同一起点、同一批有效时间，逐作业按有效秒加权。条形为相对三段法的作业占比，右列是两法各自 MAE 的作业中位数。',8.6)
gg=read('z35/groups')
d=[]
for i,scale in enumerate(['60','900']):
 ax=f.add_axes([.25,.535-.375*i,.42,.243])
 sel=[('S01','ALL','ALL','全部作业'),('S01','LoRA','ALL','LoRA'),('S01','LoRA','3+','LoRA ≥ 3 刻钟'),('S01','SD','ALL','扩散'),('X04','ALL','ALL','X04 主层')]
 ax.text(-.45,1.11,('01  /  分钟' if i==0 else '02  /  刻钟'),size=13,weight='bold',transform=ax.transAxes)
 ax.text(1.05,1.12,'改善 / 持平 / 变差',weight='bold',transform=ax.transAxes,size=10)
 ax.text(1.44,1.12,'三段 → 保留长谷 (W)',weight='bold',transform=ax.transAxes,size=10)
 ax.set_xlim(0,1);ax.set_ylim(4.5,-.5);ax.set_xticks([0,.25,.5,.75,1],['0','25%','50%','75%','100%']);ax.set_yticks([]);ax.grid(axis='x',color=grid)
 for j,(source,task,qg,desc) in enumerate(sel):
  r,=[r for r in gg if r['source']==source and r['scale_s']==scale and r['task']==task and r['qtr_group']==qg and r['cards']=='ALL' and r['family']=='ALL' and r['quality'] in ('full','PASS_MAIN')]
  d.append({k:r[k] for k in ['source','quality','task','qtr_group','scale_s','runs','bins','whole_W','position_W','dips_W','improved','ties','worse','delta_W','median_difference_W']})
  left=0
  for k,clr in [('improved',teal),('ties','#8ca1ad'),('worse',orange)]:
   width=int(r[k])/int(r['runs']);ax.barh(j,width,height=.58,left=left,color=clr);left+=width
  ax.text(-.035,j,desc+'  ('+r['runs']+')',ha='right',va='center')
  ax.text(1.05,j,'  /  '.join(r[k] for k in ['improved','ties','worse']),va='center')
  ax.text(1.44,j,f"{float(r['position_W']):.2f} → {float(r['dips_W']):.2f}",va='center')
for j,(color,label) in enumerate([(teal,'改善'),('#8ca1ad','持平'),(orange,'变差')]):f.text(.25+.095*j,.805,'■  '+label,color=(ink if label=='持平' else color),size=11,weight='bold')
done(f,3,'分时重构的增益和例外',d,'results/z35/groups.csv','前四行为 S01，存在嵌套。X04 的四卡展示导出采用独立低谷规则。持平容差为 ±0.00001 W。单箱不验证时序，误差均属事后重构。')
f=start(4,'末次评估的功率差对最后 15 秒敏感','MLPerf v6.1  ·  TTA 10 次运行，180 次评估。每个点表示一次评估均功率减紧前训练块均功率，保留原报节点测点。')
d=read('z04/pairs')
ids=sorted(set(r['run_id'] for r in d))
ax=f.add_axes([.085,.19,.403,.55]);bx=f.add_axes([.585,.19,.365,.55])
for a,ttl in [(ax,'中途评估  /  170 次'),(bx,'末次评估  /  10 次')]:
 a.set_title(ttl,loc='left',pad=32,size=13);a.grid(axis='x',color=grid);a.axvline(0,color=muted,ls='--',lw=1)
 a.set_yticks(list(range(10)),[k[-2:] for k in ids]);a.set_ylim(9.6,-.65);a.set_xlabel('评估与训练块的均功率差（W）')
ax.set_ylabel('运行编号');ax.set_xlim(-80,45);bx.set_xlim(-140,35)
for j,k in enumerate(ids):
 v=[r for r in d if r['run_id']==k and int(r['is_final'])==0]
 w=[float(r['delta_W']) for r in v]
 ax.scatter(w,j+np.linspace(-.2,.2,len(w)),color=blue,alpha=.6,s=25,linewidths=0)
 ax.scatter([np.mean(w)],[j],marker='D',color=ink,s=36,edgecolors='white',linewidths=.65)
 r,=[r for r in d if r['run_id']==k and int(r['is_final'])]
 u,z=float(r['delta_W']),float(r['delta_trim_eval_tail15_W'])
 bx.plot([u,z],[j,j],color=grey,lw=1.7);bx.scatter([u,z],[j,j],c=[orange,teal],s=58,zorder=3)
ax.text(0,1.038,'蓝点为单次评估，菱形为运行内均值',color=blue,transform=ax.transAxes)
bx.text(0,1.038,'●  原末次',color=orange,transform=bx.transAxes);bx.text(.31,1.038,'●  仅裁末次最后 15 秒',color=teal,transform=bx.transAxes)
assert min(float(r['delta_W']) for r in d if not int(r['is_final']))>=-80
done(f,4,'评估与前块功率差',d,'results/z04/pairs.csv','中途事件共用 10 次运行。原末次均差 −74.59 W，裁末尾后 +7.22 W。电表与应用时钟未独立校准，不能据此归因于评估本身。')
f=start(5,'在同一批 H200 记录中，保存与批量配置无法拆开','X04  ·  主层 122 份，保存字段已报 106 份。筛至母组和子组都有重复后仅剩 89 份，全部来自 H200。')
d=[r for r in read('z35/settings') if r['quality_status']=='PASS_MAIN' and r['gpu_type']=='H200' and r['save']]
assert len(d)==89
ax=f.add_axes([.13,.21,.30,.47]);bx=f.add_axes([.558,.21,.38,.47])
ax.set_title('两组配置只占两个格子',loc='left',pad=26,size=13)
ax.set_xticks([0,1],['保存间隔 4','保存间隔 20']);ax.set_yticks([0,1],['微批 8\n累积 4','微批 1\n累积 32'])
for j,(mb,acc) in enumerate([('8','4'),('1','32')]):
 for i,v in enumerate(['4','20']):
  count=sum(1 for r in d if (r['microbatch_size'],r['grad_accum_steps'],r['save'])==(mb,acc,v))
  ax.add_patch(plt.Rectangle((i-.49,j-.49),.98,.98,color=[teal,blue][j] if count else '#edf2f4',lw=0))
  ax.text(i,j,str(count)+' 份' if count else '缺组合',ha='center',va='center',color='white' if count else muted,weight='bold',size=15)
ax.set_xlim(-.5,1.5);ax.set_ylim(1.5,-.5)
bx.set_title('各训练方法内的四卡导出均功率',loc='left',pad=26,size=13)
bx.set_xticks(range(3),['全参数','LoRA','QLoRA']);bx.grid(axis='y',color=grid);bx.set_ylabel('四卡合计（W）')
for i,method in enumerate(['full','lora','qlora']):
 for j,v in enumerate(['4','20']):
  a=sorted(float(r['mean_W']) for r in d if r['method']==method and r['save']==v);xx=i+(-.16 if not j else .16)
  bx.scatter(xx+.08*np.sin(np.arange(len(a))*2.4),a,s=37,alpha=.73,color=[teal,blue][j],lw=0)
  bx.hlines(np.median(a),xx-.112,xx+.112,color=ink,lw=2)
bx.set_xlim(-.48,2.48)
f.text(.13,.788,'■  微批 8、累积 4、保存 4',color=teal);f.text(.37,.788,'■  微批 1、累积 32、保存 20',color=blue);f.text(.655,.788,'横线为组内中位数',color=muted)
done(f,5,'配置联动与功率分布',d,'results/z35/settings.csv','保存字段取导出值，不代表实际执行。不同方法和模型可能共变。固定卡型、模型、方法后未见重复，无法估计单个配置的独立影响。')
save(D/'index.csv',register)
print('verified figure sources',[(r['figure'],r['rows']) for r in register])
