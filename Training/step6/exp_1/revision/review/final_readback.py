"""Summarize the direct package, site and separate full-replay inspections. Never writes inside the sealed copy."""
from pathlib import Path
import sys,hashlib,json,datetime,shutil,csv,zipfile
folder=Path(__file__).resolve().parent
base=folder/'readback/Training_step6_exp_1_revision'
u=Path(sys.argv[1]).resolve()
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if not __debug__:raise SystemExit('Use Python 3.12 with assertions enabled.')
summary=read(u/'summary.json');steps=read(u/'steps.json');comparison=read(u/'comparison.json')
assert summary['raw'] and summary['browser']and summary['status']=='PASS'
assert summary['compared']==len(comparison)==162 and summary['commands']==len(steps)==28
assert summary['exact']==160 and all(x['exit']==x['expected']for x in steps)
for r in comparison:
    p=base/r['path'].replace('tests/ui/','tests/ui_02/')
    q=u/'run'/r['path']
    assert sha(p)==r['archive']and sha(q)==r['replay']
    if r['result']=='EXACT':assert sha(p)==sha(q)
    else:
        assert r['result']=='UTC_ONLY'
        a,b=read(p),read(q);a.pop('utc');b.pop('utc');assert a==b
for group in ('prototype','src','config'):
    for p in (base/group).glob('*'):
        if p.is_file():assert sha(p)==sha(u/'run'/p.relative_to(base))
d=read(folder/'delivery.json');z=folder/d['archive_name']
assert d['sha256']==sha(z)
with zipfile.ZipFile(z)as archive:
    assert archive.testzip()is None and len(archive.namelist())==333
    for n in archive.namelist():
        assert hashlib.sha256(archive.read(n)).hexdigest()==sha(folder/'readback'/n)
site=read(folder/'readback_site.json');num=read(folder/'direct_numeric.json');ext=read(folder/'readback_handoff.json')
assert site['result']==num['result']=='PASS'and ext['exit']==0 and len(site['checks'])==2
assert num['archive_sha256']==d['sha256'] and not site['errors']and not site['unwanted']
with (base/'audit/acceptance.csv').open(encoding='utf-8-sig')as f:tasks={x['task']:x['status']for x in csv.DictReader(f)}
assert tasks==ext['review']['tasks']
result={'核验时刻UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'结果':'PASS','说明':'专项修订完成，整机独立验证仍受阻',
 '六项任务':tasks,'文件数含清单':d['files_including_manifest'],'压缩包字节':d['compressed_bytes'],'审查包SHA256':d['sha256'],
 '全部成员解压校验':'PASS','核验统计':d['verification'],'随包检查':ext['review'],'基于解压副本执行一键复跑':summary,
 '核对源码':['src','prototype','config'],'离线跳转回填与提示':site['checks'],'外部请求数':len(site['unwanted']),
 '从压缩包数据直接验算':num['audit'],'全仓状态说明':'结项检查时其他目录新增228条记录，保留REVIEW。原134253条均在，分支提交和受保护文件内容无变化。',
 '未解决':'T04 无合格同窗全路整机有功电量。T05 不具备独立验证、确定典型差额或冻结新参数的条件。'}
output=folder/'package_replay'
output.mkdir(exist_ok=False)
for n in ('summary.json','steps.json','comparison.json'):
    shutil.copyfile(u/n,output/n)
for n in summary['utc_only']:
    shutil.copyfile(u/'run'/n,output/('repeat_'+Path(n).name))
with (folder/'审查包复验回执.json').open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
print('Review package verified',d['files_including_manifest'],d['sha256'],summary)
