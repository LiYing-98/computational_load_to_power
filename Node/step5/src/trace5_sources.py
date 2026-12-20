"""Search trail, versioned raw materials and provenance. Never run third-party code."""
from common5 import *
import struct,zipfile,zlib
T=R/'.runtime/trace'
VT='2e3913b7253f18a374dbe006eeaf0ff10bf96dc8'
VU='8f0f2e7a3140e29d70759289f98c9b8fda320655'
UG='https://github.com/'
TEAM=UG+'Team37-OptimusPrime/energy-partitioning-paper/tree/'+VT
UTIL=UG+'utilidata/power-aware-module/tree/'+VU
N03='https://doiserbia.nb.rs/img/doi/1820-0214/2025/1820-02142500023K.pdf'
N04='https://publikationen.bibliothek.kit.edu/1000191383/177131571'
CPU='https://www.intel.com/content/www/us/en/products/sku/92981/intel-xeon-processor-e52630-v4-25m-cache-2-20-ghz/specifications.html'
GPU='https://www.nvidia.com/content/nvidiaGDC/zz/en_ZZ/titan/titan-v.html'
FAMILY='T5KIM'
HOST='T5TV'
LAB='T5UTIL'
B200='T5HGX'
DATE='2026-12-20'
files={'ID':('S-idle','T_solo_s-idle-r1.csv'),'GM':('S-GEMM','T_solo_s-gemm-r1.csv'),
       'LL':('S-GPU-LLM','T_solo_s-gpu_llm-r1.csv'),
       **{f'I{i}':(f'CG-I{i}',f'T_conc_cg-i{i}.csv')for i in range(1,5)}}

def j(f):
 return json.loads((T/f).read_bytes())
def table(name,rows):
 out('trace/'+name+'.csv',rows,header(name))
def manifest():
 # Freeze the checked acquisition time. Re-download never changes research provenance.
 path=R/'trace/inputs.csv'
 if path.exists():raw=read(path)
 else:
  raw=[j(p.name)for p in sorted(T.glob('*.info')) if p.name not in (
   'utilread.txt.info','util.csv.info','n04paper.pdf.info','U3.info','U6.info')]
  for x in raw:
   if x['name'].startswith(('T_','K','t400')):
    b=(T/x['name']).read_bytes()
    x['blob_id']=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
    parts=x['url'].split('/');loc={'Team37-OptimusPrime':'team','utilidata':'power-aware-module','gsharko':'t400-llm-bench'}[parts[3]]
    ref=parts[5]+':'+'/'.join(parts[6:])
    blob=subprocess.check_output(['git','-C',str(T/loc),'rev-parse',ref],text=True).strip()
    assert blob==x['blob_id'],x['name']
  out(path,raw)
 for x in raw:
  assert sha(T/x['name'])==x['sha256'],x['name']
 return {x['name']:x for x in raw}

def zip_audit():
 # These two supplementary Zenodo leads are unrelated to Node/step3 N03 and N04.
 a,b=j('n03.json'),j('n04.json')
 assert a['id']==j('n03up.json')['id']==21058153 and a['metadata']['access_right']=='restricted'
 assert b['id']==j('n04up.json')['id']==20083679 and len(b['files'])==1
 assert b['files'][0]['size']==298424939
 tail=T/'n04tail.bin';chunk=(T/'n04slice.bin').read_bytes();rows=[]
 with zipfile.ZipFile(tail)as z:
  assert len(z.infolist())==397
  for x in z.infolist():
   if not x.filename.startswith('llm/inference/'):continue
   start=x.header_offset+int(j('n04tail.bin.info')['byte_range'].split('-')[0])
   row=dict(archive_id='Zenodo 20083679',archive_member=x.filename,bytes=x.file_size,offset=start,
            compressed_bytes=x.compress_size,content_checked=False,role='directory'if x.is_dir()else'input prompts')
   if x.filename.endswith(('sh','md')):
    raw=chunk[start-int(j('n04slice.bin.info')['byte_range'].split('-')[0]):]
    assert raw[:4]==b'PK\x03\x04'
    length=30+sum(struct.unpack('<HH',raw[26:30]))
    data=zlib.decompress(raw[length:length+x.compress_size],-15)
    assert zlib.crc32(data)==x.CRC and len(data)==x.file_size
    row.update(crc32=hex(x.CRC),sha256=hashlib.sha256(data).hexdigest(),content_checked=True,role='documentation or execution script')
    for w in ('nvidia-smi','rocm','power','ipmi','pdu','bmc','redfish','wall power','rapl'):
     row[w+'_hits']=data.lower().count(w.encode())
   rows.append(row)
 assert sum(x['content_checked']for x in rows)==3
 out('trace/zenodo20083679.csv',rows)

def catalog(raw):
 sr=[];search=[]
 def put(i,f,title,v,url,loc,lic,unit,level,nm,notes,doi='',parent=''):
  sr.append(dict(source_id=i,study_id=f,family_id=f,title=title,version=v,url=url,doi=doi,
   locator=loc,accessed=DATE,license=lic,original_unit=unit,data_level=level,
   input_sha256=raw[nm]['sha256'] if nm else '',parent_ids=parent,notes=notes,manifest_key=nm))
 def qry(rd,id,q,ch,url,result,limit,nextstep):
  search.append(dict(search_id='T5Q%02d'%(len(search)+1),round=rd,target_id=id,query=q,date=DATE,channel=ch,
   candidate_url=url,outcome=result,blocker=limit,next_action=nextstep,new_qualified_servers=0,new_qualified_contrasts=0))
 q1='"wall power" "GPU" "inference" "llm" in:readme'
 q2='"pdu" "vllm" "power" "energy" in:readme'
 put(FAMILY,FAMILY,'Energy Behavior of AI Workloads under Resource Partitioning',VT,TEAM,
     'README Hardware, data/summary.csv, data/solo_s-{gpu_llm,idle,gemm}-r1.csv, data/conc_cg-i1..4.csv, analysis/merge_data.py:88–115',
     'README 仅声明学术用途，未再分发原始文件','W, s, MiB','仓库已合并时序','T_summary.csv',
     '哈希对应 summary.csv，其余见 inputs.csv。论文 DOI 与仓库标题冲突。所有时序仅 X')
 put(LAB,LAB,'Karman Power Aware Module',VU,UTIL,'README L106–140, datasets/sample1..4, services/data-replay/src/main.rs, data-exporter/src/data_product_listener.rs',
     '仓库软件 Apache-2.0，数据未另证','W, epoch ms','三路 PDU 原始周期统计','KREADME.md','哈希对应 README。四份记录见 inputs.csv')
 qry(1,FAMILY,q1,'GitHub',TEAM,'双 Titan V。确认 62 行总表，全部 5 次 GPU-LLM 和 2 对照可取','已合并，墙表时钟丢失','追查采集脚本和另一仓库')
 qry(1,LAB,q2,'GitHub',UTIL,'HGX B200 八卡 Qwen3 四组实录','仅见入口三路功率','查全量列和回放代码')
 for rd,k,q,r,g,nxt,lic in [
 (1,'U5','"ipmi" "vllm" "power" "dataset" in:readme','代码有 IPMI 能力，检查仓库树','未见实际配套 CSV','待发布运行日志','MIT'),
 (2,'U1','"wall" "GPU" "RAPL" "LLM" "experiment" "data" "cgroup" in:readme','同团队项目提供代码','要求另外放置数据，不能当第二次实验','查同用户其他仓库','未核'),
 (2,'t400read.md','"LLM" "power" "ipmitool" "nvidia-smi" "inference" in:readme','8 行，每行 5 次汇总，BMC DCMI 约 1 Hz','energy_vm105.csv 仅系统中位数及基准，无全卡实测','核 join_energy.py 后排除','MIT'),
 (2,'U2','"shelly" "nvidia-smi" "inference" "power" in:readme','Shelly 采集软件','仓库未见配套时序','等待公开采集结果','MIT'),
 (2,'U4','"vllm" "power" "energy" in:readme','JouleShare GPU 归因','未取得独立整机配套表','仅作线索','代码 MIT'),
 (2,'U7','"dcmi" "vllm" "power" in:readme','Ascend 910B 方案','检查 README 未见同窗整机及全部卡 W','查实测前拒答','README MIT'),
 (2,'U9','"vllm" "redfish" "energy" "benchmark" in:readme','调度和能耗预算软件','未取到配套公开测量时序','等待公开采集结果','README Apache 2.0'),
 (3,'U10','user:Team37-OptimusPrime','TrackA 同团队机理研究','不能核定新主机或异日复测','同源线索不新增主机','未核')]:
  url=raw[k]['url'];project='/'.join(url.split('/')[3:5])
  fam=FAMILY if k in ('U1','U10')else'T5aux_'+k.split('.')[0]
  key='T5ref_'+k.split('.')[0]
  qry(rd,key,q,'GitHub',url,r,g,nxt)
  put(key,fam,project,url.split('/')[5],url,'README'+(', results/energy_vm105.csv, scripts/join_energy.py'if k=='t400read.md'else''),lic,'','检索线索',k,r+'。'+g)
 for i in range(1,6):
  k=f'HF{i}.json';item=raw[k];url=item['url']
  qry(1,'HF',url.split('search=')[1].split('&')[0],'Hugging Face datasets API',url,
      f'名称检索返回 {len(j(k))} 项','仅名称及摘要','精选数据卡核查，未命中不可解释为无此数据')
 for i,note in enumerate(['仅 .gitattributes','M2 边际能耗','ORFEO，转交独立复核以免重复计数','RTX 5080 板卡能耗'],1):
  k=f'HFC{i}.json';card=j(k);key=f'T5HF{i}';url='https://huggingface.co/datasets/'+card['id']
  qry(2,key,card['id'],'Hugging Face 数据卡',url,note,'未单独建立 N∩G 的 LLM 资格','仅作线索')
  put(key,key,card['id'],card['sha'],url,'dataset API card + siblings',card.get('cardData',{}).get('license','未标注'),'','检索线索',k,note)
 for k,q,note in [('n03.json','GPU Power Super-Resolution','访问 restricted，公开元数据无可取文件，未绕过权限'),
                  ('n04.json','AI Application Benchmarking Power-Aware','397 个目录项，llm/inference 下 1 README、2 脚本、1 输入语料及目录。无该子树的配套测量 CSV')]:
  d=j(k);u='https://zenodo.org/records/'+str(d['id']);key='T5Z'+str(d['id'])
  put(key,key,d['metadata']['title'],str(d['id']),u,'Zenodo record, versions/latest'+(', ZIP llm/inference/'if k=='n04.json'else''),'CC BY 4.0 见记录元数据','','元数据与可取得的目录和程序',k,note,d['doi'])
  qry(3,key,q,'Zenodo 版本及文件复核',u,note,'无法支持同窗扣减','与 Node/step3 N03、N04 无关')
 assert 'Miners' in j('xref.json')['message']['title'][0]
 url=raw['xref.json']['url']
 qry(3,FAMILY,'10.3390/app15063129','Crossref',url,j('xref.json')['message']['title'][0],'与 README 所列论文不符','隔离错误引用，仅按独立代码仓库')
 qry(3,FAMILY,'user:Team37-OptimusPrime + merge_asof + wall_power + concurrent_power','GitHub 原始文件',TEAM,'异机串口表，最近邻容差 2 s，缺原始表时标','时钟、设备序列号、输入独占范围未核','只作 X 代理')
 qry(3,LAB,'stream_name, real_power, phase_a, phase_b, GPU power.draw','GitHub 原始文件',UTIL,'四份完整 CSV，phase_b 由回放程序重复填充','上限并非 G 实测，缺 N 归属','仅三路各加一次')
 for key,q,url,r in [('CPU','site:intel.com Xeon E5-2630 v4 85W 10 cores 20 2.2 DDR4 2133 2S',CPU,'10C/20T，2.2 GHz，85 W，最高双路'),
                     ('GPU','site:nvidia.com TITAN V 250W 12 GB specs GPU',GPU,'Volta 12 GB HBM2，250 W TDP')]:
  qry(3,FAMILY,q,'厂商规格',url,r,'不能证明实际设备、设置或校准','仅物理可行性参照')
 for key,q,u,point in [('N03','"Koszczał" "vinnana" NVML "WT310E" datasets github raw archive',N03,'pp9、11–12 表 3，训练平台，仅取得论文'),
                       ('N04','"voigtlaender" "TOpAS" GPU training power IPMI KIT repository zenodo github TauTransformer',N04,'pp85–87、189–195，含已发表绘图曲线')]:
  qry(3,key,q,'论文及作者资料回查',u,point,'未获得独立配对原始计量时序','不提升证据等级')
 table('search',search);table('sources',sr)
 return raw

def provenance():
 table('hosts',[
  dict(host_id=HOST,host_proof='README Hardware，按同一实验台保守聚类，缺机器序列号',family_id=FAMILY,platform='ASUS X99-E WS',count_unit='lab_host',
       gpu_sku='NVIDIA TITAN V 12 GB',gpu_form='board',installed_gpus=2,physical_gpu_ids='logical 0,1 only',cpu_sku='Intel Xeon E5-2630 v4',
       installed_sockets=1,physical_socket_ids='package-0 by name',memory_GB='32 GiB DDR4-2133',storage='Samsung 860 SSD 1 TB + HGST HDD 4 TB',topology_source=TEAM),
  dict(host_id=B200,host_proof='README 单一平台，未核实单机独占 PDU',family_id=LAB,site='Utilidata lab',platform='HGX',count_unit='PDU_inlet',gpu_sku='NVIDIA B200',installed_gpus=8,topology_source=UTIL)])
 chan=[]
 for id,dev,role,meter,bound,origin,col,gap in [
 ('N','serial meter','N?','USB meter','wall','Raspberry Pi','wall_W','合并表无墙表原时戳，供电路未核全'),
 ('G0','logical GPU 0','G0','nvidia-smi','board?','server','gpu0_W','缺 UUID 和卡号映射'),
 ('G1','logical GPU 1','G1','nvidia-smi','board?','server','gpu1_W','缺 UUID 和卡号映射'),
 ('C','package-0','C?','RAPL','package-0','server','rapl_package-0_W','区间末记，energy_uj 未发布，无法复核回绕'),
 ('D','dram','D?','RAPL','dram','server','rapl_dram_W','无独立校验，保留在 R')]:
  chan.append(dict(channel_id='T5_'+id,host_id=HOST,source_id=FAMILY,physical_device_id=dev,quantity=role,meter_kind=meter,
        meter_boundary=bound,native_unit='W',sample_ms=1000,clock_source=origin,derived_from=col,
        lineage='measurement/*.py -> analysis/merge_data.py -> data/*.csv',verified=False,gap=gap,
        schedule='标称轮询周期，合并后实际间隔见 quality.csv'))
 for i in range(1,4):
  chan.append(dict(channel_id=f'T5_K{i}',host_id=B200,source_id=LAB,physical_device_id=f'karman{i}',quantity='real_power',
       meter_kind='Karman',meter_boundary='PDU inlet',native_unit='W',sample_ms=1000/60,clock_source='CSV epoch ms',
       derived_from='phase_a only',lineage='three-phase single-cycle, 32 kS/s waveform',verified=False,gap='三路可加，单机归属未证'))
 table('channels',chan)

def initialize():
 raw=manifest()
 zip_audit()
 catalog(raw)
 provenance()
 return raw
