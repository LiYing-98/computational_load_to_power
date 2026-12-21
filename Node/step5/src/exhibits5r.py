"""Update review subsets and decision charts from rebuilt tables."""
from fig5 import *
def extracts():
 out('analysis_evidence.csv',[r for r in read('evidence/windows.csv') if r['source_id']!='O5N'])
 out('analysis_drift.csv',[r for r in read('orfeo/drift_metrics.csv') if r['aggregation']=='all' and r['test_group']=='all' and r['regime'] in ('half','own_NG')])
def calibration():
 v=read('revision/blackwell/calibration.csv')
 f=frame('09','分部署标定对 B 有稳定收益，对 R 则取决于标定档','两种方法都用两个档位均值，名义观测共 1,800 秒。每个标定档留下相同的八个测试点。')
 for i,k in enumerate('BR'):
  a=axes(f,[.08+.473*i,.235,.37,.38],['B　非 GPU 合计','R　扣除 CPU 封装后的剩余项'][i],'留出平均绝对误差（W/台）')
  for op,label,color in [('pooled','共享常量',gold),('separate','分部署常量',teal)]:
   vals=[float(x['MAE_W'])for x in v if x['quantity']==k and x['operator']==op]
   a.plot(range(5),vals,'o-',color=color,label=label,lw=2.6,ms=8)
  a.set_xticks(range(5),['1','2','4','8','16']);a.set_xlabel('标定档（请求/秒）');a.set_ylim(0,40);a.legend(frameon=False,ncol=2,loc='lower center')
 note(f,'相同的物理机上，换部署也改变了参与卡数与精度。只比较同一个标定档的两种方案，横向各档的测试样本不同。','来源  Blackwell 表 III，10 个三次运行均值。点间连线只用于识别方案，不能用于推算未观测档。')
 export(f,'09_calibration',v)
def robustness():
 v=[r for r in read('revision/orfeo/routes/summary.csv') if r['case']=='fixed95' and r['train_version']=='legacy' and r['width_s']=='60' and r['route'] in ('direct_NG','direct_NGC') and r['method']=='mean']
 u=[x for x in read('revision/orfeo/rounding/differences.csv') if x['component']=='R']
 f=frame('10','训练门槛与舍入顺序都可能改变结论','左图只用同日遥测。右图只用推理论文。两组资料没有可配对的实测时间键。')
 a=axes(f,[.077,.236,.36,.374],'同日历史扩大后的误差','七机等权 MAE（W），固定原 416 个测试分钟')
 b=axes(f,[.588,.236,.35,.374],'换卡配置的 ΔR 范围','强度相减与 Other 单独取整（W/台）','x')
 for i,(route,label,color) in enumerate([('direct_NGC','三路同窗',teal),('direct_NG','扩充两路',gold)]):
  y=[next(float(r['host_MAE_W'])for r in v if r['route']==route and r['train_pct']==str(x)) for x in (90,95,99)]
  bars=a.bar(np.arange(3)+.18*(2*i-1),y,.34,label=label,color=color)
  a.bar_label(bars,fmt='%.2f',fontsize=10,padding=3)
  sub=[r for r in u if r['assumption']==('subtract','Other')[i]]
  for j,row in enumerate(sub):
   y0=4-j+.13*(1-2*i)
   b.plot([float(row[k])for k in ('lo_W','hi_W')],[y0]*2,color=color,lw=3,label=None if j else ['强度相减','Other'][i])
   b.scatter([float(row['delta_W'])],[y0],s=38,color=color)
 a.set_xticks(range(3),['90%','95%','99%']);a.set_xlabel('训练窗覆盖门槛');a.set_ylim(0,22);a.legend(frameon=False,ncol=2,loc='upper center')
 b.set_yticks(range(4,-1,-1),[r['from_key'][2:]+' → '+r['to_key'][2:] for r in sub]);b.axvline(0,ls='--',color=muted);b.set_ylim(-.48,5.3);b.legend(loc='upper center',ncol=2,frameon=False)
 note(f,'90% 训练门下扩充历史反而增大误差。右图第二行 GPT-OSS 由 4 卡换为 8 卡，只有 Other 单独取整假设排除了零。','左图按旧表固定测试键，修订后两位小数结果相同。右图范围仅含末位舍入传播，不能解释为统计置信区间或调节能力。')
 export(f,'10_sensitivity',v+u)
if __name__=='__main__':extracts();calibration();robustness()
