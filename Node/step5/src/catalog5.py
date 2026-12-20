from common5 import *
import fitz
from bs4 import BeautifulSoup
def main():
 raw=R/'.runtime/raw';h=R/'../step4/.runtime/h100';t=[];inventory=[]
 for p in sorted([*raw.glob('*.meta'),*raw.glob('turbo/*.meta'),*(h.glob('turbo*.data.meta.json')),h/'turbo.meta.meta.json',h/'infra.pdf.meta.json'],key=str):
  if not p.is_file():continue
  v=json.loads(p.read_bytes());q=p.with_name(p.name.split('.meta.json')[0] if p.name.endswith('.json')else p.name[:-5])
  val=sha(q)if q.exists()else''
  if val and v.get('sha256'):assert val==v['sha256'],q
  inventory.append(dict(key=os.path.relpath(q,R).replace('\\','/'),url=v.get('url',''),retrieved=v.get('checked',v.get('utc','')),bytes=q.stat().st_size if val else None,sha256=val,begin=v.get('start'),end=v.get('end'),range=v.get('content_range'),md5=v.get('md5'),status=v.get('status',v.get('attempt'))))
 for f in list(sorted(h.glob('*.json')))+[h/'infra.pdf']:
  if f.stem not in ('nv','sensor','turbo','api','infra','index'):continue
  inventory.append(dict(key=os.path.relpath(f,R).replace('\\','/'),bytes=f.stat().st_size,sha256=sha(f),status='frozen input'))
 out('inputs/acquired.csv',inventory)
 questions=json.loads((R/'inputs/web_search.json').read_bytes())
 notes={'a':'回查 TPB 计量实现、Blackwell v2 和论文数据入口','b':'GPU 方法不能补出独立整机，边缘平台见字段检查','c':'v6.1 查 has_power，v5.1 回上游 WT500 曲线','dgx':'原文索引 p9，整机单次读数和 GPU 合计','cn':'A2 规格及算力文章，未见联合测量；工具情景分列','cot':'转代码、PDU/GPU 记录与十次归档','air':'核对整机传感器名与汇总口，冷却训练对照单列','repeat':'查多次会话和退载记录，未找到可联到部署的完整三态'}
 for name,q in questions.items():
  for i,u in enumerate(q['screen']):
   t.append(dict(search_id='W'+name+str(i),round=q['round'],target_id=name,query=' | '.join(q['q']),date='2026-12-20',channel='web joint queries, selected top hits',candidate_url=u['url'],outcome=notes[name],blocker='组级检索日志，单个命中不是核验材料',next_action='逐源结论查 sources、history、inputs/acquired',title=u['title']))
 ml=read('.runtime/raw/ml6');assert not any(yes(x['has_power'])for x in ml)
 out('audit/mlperf61.csv',[dict(organization=k[0],n=len(g),with_power=sum(yes(r['has_power'])for r in g),locator='summary.csv#has_power',scope='per submission row; design_power_watts excluded')for k,g in groups(ml,'Organization').items()])
 checks=[]
 for name,v in [('unmeas',(2,'GPU power draw')),('coPaper',(7,'RAPL')),('atlas',(0,'800I A2')),('ascend',(0,'910')),('ml6',(0,'has_power'))]:
  f=raw/name;n,field=v
  s=' '.join(fitz.open(f,filetype='pdf')[n-1].get_text().split())if n else (' '.join(BeautifulSoup(f.read_bytes(),'html.parser').stripped_strings)if name!='ml6'else' '.join(ml[0]))
  assert field in s
  checks.append(dict(name=name,field=field,page=n or 'HTML/CSV',hash=sha(f),url=json.loads(Path(str(f)+'.meta').read_bytes())['url'],decision=dict(unmeas='预测GPU，不提供匹配的全机标签',coPaper='含GPU加RAPL估算，不能当独立输入；其他插座平台不能代扣同窗全卡',atlas='服务器规格，静态正文未见配对功率',ascend='仅取得静态页框架，未取到可核实的配对表',ml6=f'{len(ml)}行，has_power 均否；不可用设计功率代替')[name]))
 out('audit/field_readback.csv',checks)
 for s in read('evidence/sources.csv'):
  k=s['source_id']
  if k.startswith(('T5','L5-')):continue
  t.append(dict(search_id='src-'+k,round=3 if k.startswith('CT')else 2 if k in ('CM','O5C','O5I')else 1,target_id=k,query='作者数据与论文反向追踪 '+s['title'],date='2026-12-20',channel='primary source',candidate_url=s['url'],outcome=s['locator'],blocker=s['notes']or'计量边界与状态逐记录审核',next_action='见 evidence/windows.csv 及同来源专题'))
 out('evidence/search.csv',t+read('trace/search.csv'),header('search'))
 wins=read('evidence/windows.csv');pairs=read('evidence/pairs.csv')
 direct={s['target_id']:int(s['round'])for s in t if s['search_id'].startswith('src-')}
 out('evidence/rounds.csv',[dict(round=i,records=sum(str(x['round'])==str(i)for x in t+read('trace/search.csv')),new_verified_inference_servers=len({w['host_id']for w in wins if direct.get(w['source_id'],1)==i and yes(w['eligible_B'])}),new_qualified_pairs=sum(yes(p['eligibility']) and direct.get(p['source_id'],1)==i for p in pairs),progress=msg,remaining=missing)for i,msg,missing in [(1,'三册397条与Step4的45条重查，双卡台1个、B200三路记录4组，ORFEO七个主机名可关联','仪表边界、机号、GPU映射和服务事件'),(2,'双封装、转速、IPMI整机替代口、双机冷却8对及国产配置','同配置重复与柜级分拆'),(3,'压缩归档2000次，抽10次，回查同机复测、TPB版本与KIT矢量图','未见能同时确认全部链路和事件的跨机留出，转补测')]])
 print('source review',len(inventory),len(ml))
if __name__=='__main__':main()
