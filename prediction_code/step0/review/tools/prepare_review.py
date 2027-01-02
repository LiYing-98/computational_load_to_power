"""Cross-index local receipts, runtime metadata, and distribution boundaries."""
from base import *
from collections import Counter, defaultdict
def pre(o,v):
 e=v/'environment';pt=v/'portable';lab=js(e/'lab.json');portable=js(e/'portable.json');env=rows(e/'runtime.csv')
 libs=portable['modules'];dist=[]
 use={'CPython':'Windows 解释器、标准库与运行时','cloudpickle':'joblib.externals.loky 导入','pyarrow':'特征 Parquet','psutil':'年度进程计量','pillow':'绘图和字体探针，可选','numpy':'数值及上游采样','pandas':'时序、表格、特征','scipy':'模型依赖及稀疏矩阵','scikit-learn':'冻结管线、树与预处理','joblib':'受信管线反序列化','threadpoolctl':'线程限制','python-dateutil':'时间类型','tzdata':'Windows 时区数据','six':'CatBoost、dateutil 兼容','packaging':'依赖版本解析','catboost':'L0A / L1','xgboost':'L0 / L4'}
 vendor=rows(pt/'B.csv')
 for name,usage in use.items():
  s=libs.get(name,{});group=[r for r in env if r['package']==name]
  if name in ('xgboost','catboost'):group=[r for r in vendor if r['path'].startswith('step5/.packages/'+name)]
  assert group and lab['modules'].get(name,{}).get('version')==s.get('version')
  dist.append(dict(name=name,version=s.get('version',lab['sys_version'].split()[0]),use=usage,files=len(group),size=sum(int(x['size']) for x in group),hint=s.get('licence_hint','CPython 随附许可'),evidence=' | '.join(s.get('notices',['LICENSE.txt'])) or '未见独立许可文件，需供应方补证',scope='本机重建验证，通过目标平台与许可审查后另行装配' if name!='catboost' else '缺授权链及原分发材料，不外发',status='BLOCKED'))
 for n,t,a in [('研究后端及工程档案','预测及业务生成','冻结决定只核定科研范围，未提供再分发批准'),('L/B 模型及表格参数','预测','只按摘要从受信本地原件装配'),('业务样本、已排程原件、气象','生成、预测、复验','项目方提供使用范围和分发依据'),('Windows 组件及字体','系统服务和可选绘图','操作系统提供，系统 DLL 与字体文件不打包'),('原生库及嵌入第三方组件','加载与加速','需补目标平台二进制、许可、通知和来源记录')]:
  dist.append(dict(name=n,use=t,evidence=a,scope='不随审查包',status='BLOCKED'))
 write(e/'distribution.csv',dist)
 write(e/'versions.csv',[dict(package=n,lab=a['version'],portable=libs[n]['version'],lab_path=a['file'],portable_path=libs[n]['file'],entry_sha256=a['sha256'],same_entry=a['sha256']==libs[n]['sha256'],purpose=use[n]) for n,a in lab['modules'].items()])
 (e/'requirements.lock.txt').write_text('# Locked versions for the tested application environment. Supply vetted Windows CPython 3.12 wheels separately.\n'+'\n'.join(n+'=='+s['version'] for n,s in sorted(libs.items()) if n not in ('catboost','xgboost'))+'\n# Separate original project dependencies under step5/.packages: catboost==1.2.8, xgboost==3.0.5\n',encoding='utf8')
 write(pt/'回传表.csv',[dict(test_id=n,验收项=item,状态='BLOCKED',实测设备类型='',操作系统版本='',CPU架构='',Python来源及版本='',网络与原目录隔离='',动态库与清单核验='',中文空格路径='',冷启动秒='',实际组合数='',运行ID及回执摘要='',通过数='',失败原因='无已授权的独立第二设备回执',复验='见部署说明') for n,item in [('T1','Windows x64 独立设备环境重建'),('T2','C 五入口与跨日'),('T3','L3+B3 新预测'),('T4','36 对年度短窗'),('T5','Workload C 与 D 重生成联算'),('T6','macOS 独立系统与架构')]])
 logged={};cases=[]
 def reg(c,root,p,f):
  if not p.is_file():return
  h=sha(p);cases.append(dict(test_id=c,root=root,path=f,sha256=h,size=p.stat().st_size))
 live=js(v/'evidence/chain/live_c.json')
 for tag,key in [('C_HANDOVER',live),('C_FIRST',live.get('earlier_receipt'))]:
  if not key:continue
  d=key['out'].removeprefix('RUN/')
  for n in (d+'.txt',d+'/complete.json',d+'/seal.json',d+'/checkpoints/450.json'):
   assert (o/n).resolve().is_relative_to(o.resolve())
   reg(tag,'RUN',o/n,n)
 for x in rows(v/'annual_pairs.csv'):
  for n in ['summary.json','complete.json','seal.json','selection.json.gz','effective.json','inference.csv.gz','deployments.json.gz']:
   r='matrix/annual/'+x['test_id']+'/'+n;reg(x['test_id'],'RUN',o/r,r)
 for x in rows(v/'negatives.csv'):reg(x['test_id'],'RUN',o/x['evidence'],x['evidence'])
 for x in rows(v/'api_live.csv'):
  reg(x['test_id'],'REVIEW',v/x['evidence'],x['evidence'])
  if x.get('output'):
   for f in ('seal.json','complete.json','summary.json'):
    n='chain/r1/'+x['output']+'/'+f;reg(x['test_id'],'RUN',o/n,n)
 for x in rows(v/'model_points.csv'):
  n=x['evidence'].removeprefix('LAB/').split('#')[0]
  if n not in logged:logged[n]=sha(o/'lab'/n)
  cases.append(dict(test_id=x['test_id'],root='LAB',path=n,sha256=logged[n],size=(o/'lab'/n).stat().st_size))
 for x in rows(v/'modules.csv'):reg(x['test_id'],'REVIEW',v/x['evidence'],x['evidence'])
 for x in rows(v/'workload.csv'):reg(x['test_id'],'REVIEW',v/x['evidence'],x['evidence'])
 for x in rows(v/'tracks_16.csv'):
  if x['run']=='PASS':
   path=js(v/x['evidence'])['source'].removeprefix('LAB/')
   for f in ['seal.json','complete.json','summary.json','measurement_status.json']:reg(x['track'],'LAB',o/'lab'/path/f,path+'/'+f)
 for x in rows(pt/'comparison.csv'):
  d=('离线 重建/' if x['trial'].startswith('中文') else '')+'runs/'+x['trial']+'/out/'+x['test_id']+'/seal.json'
  cases.append(dict(test_id=x['trial']+'/'+x['test_id'],root='PORT',path=d,sha256=x['seal'],size=''))
 write(v/'evidence/raw_index.csv',cases);print('receipt_index',len(cases),len({c['test_id'] for c in cases}))
if __name__=='__main__':pre(*map(Path,sys.argv[1:]))

