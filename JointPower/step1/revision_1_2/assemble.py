"""Combine two successful fresh runs for review. Uses only local evidence and original data."""
import csv,shutil,sys,os
from pathlib import Path
from verify import data,save,N,ROOT,sha,checks,inventory,compare

def gates():
    parts={}
    def include(path,rows):
        for k,v in rows.items():
            if not v['tested']: continue
            parts.setdefault(k,[]).append((path,v))
    e=N/'evidence'
    env=data(e/'preservation.json')
    assert env['status']=='PASS' and not env['changed']
    repeat=data(e/'repeat.json')
    assert repeat['status']=='PASS' and not repeat['different']
    def ok(n): return dict(status='PASS',tested=n,passed=n,max_abs_diff=0,expected_rejections=0,not_run=0)
    include('evidence/preservation.json',{'A01':ok(1)})
    for mod,num in [('train','A07'),('facility','A10'),('legacy','A09')]:
        path=f'evidence/{mod}/check.json'
        include(path,{num:data(N/path)})
    include('evidence/gpu/check.json',data(e/'gpu/check.json'))
    include('evidence/negative.json',data(e/'negative.json')['summary'])
    include('evidence/joint/check.json',data(e/'joint/check.json')['gates'])
    assert all((N/k).is_file() and sha(N/k)==v for k,v in repeat['hashes'].items())
    include('evidence/repeat.json',{'A14':ok(repeat['files'])})
    include('evidence/logs/offline.txt',{'A14':ok(1)})
    for doc in ['report.md','README.md','handoff_to_step2.md','taskbook.md','independent.py','check_files.py',
                'contracts/api.md','configs/minimal.json','configs/detailed.json','verify.py']:
        assert (N/doc).stat().st_size>0
    assert (N/'taskbook.md').read_bytes()==next((N/'task').glob('Codex*.md')).read_bytes()
    with (N/'task/acceptance_template.csv').open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
    notes=[
      '12个模型绑定及一次覆盖全基线的检查，原路径和版本见 before.json 及各专业 sources。',
      '解析、选择、来源、覆盖与冲突。示例见 configs/。',
      '596条参考和2454条系数，另含缓存、顺序和输入异常。',
      '组合逐键、算术夹具及整站36组见 evidence/joint/center36.csv。',
      '36×130点、专业样例和整站满载回执。精确100%覆盖前仍取原值。',
      '主机卡位与时长逐例核销，另有错位和逆序。',
      '原生、扩展、四策略及整站训练，见 evidence/train/components.csv。',
      '等价路径、目录、借用、缺失和冲突，见 evidence/joint/balance.csv。',
      '旧版分段刻钟小时与分组共266项，另登记15例，见 evidence/joint/migration.json。',
      '制冷同驱动对照、独立热量平衡和整站缺测等，最大值含热平衡 kJ。',
      '按整站分段计数，另验刻钟、小时、期间及不完整窗。',
      '切点、跨日恢复、补齐和异常断点，见 evidence/joint/midnight/。',
      '含受控替身和公共入口错误，预期拒绝是通过中的子集。',
      '动态文件逐字节比对及离线复核。压缩包校验在包外另附回执。']
    for r,note in zip(rows,notes,strict=True):
        vals=parts[r['id']]
        r['evidence_path']=' | '.join(p for p,_ in vals)
        for key in ['tested','passed','not_run','expected_rejections']: r[key]=sum(v[key] for _,v in vals)
        r['max_abs_diff']=max(v['max_abs_diff'] for _,v in vals)
        r['notes']=note
        r['status']='PASS' if r['tested']==r['passed'] and not r['not_run'] and all(v['status']=='PASS' for _,v in vals) else 'FAIL'
    answer=dict(status='PASS' if len(rows)==14 and all(r['status']=='PASS' for r in rows) else 'FAIL',
                review='待科研复审',formal=False,scope='short periods; synthetic + archived; not field validation',
                live_model_runs=2,gates=rows)
    save(N/'acceptance.json',answer)
    with (N/'acceptance_matrix.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows: print(r['id'],r['tested'],r['expected_rejections'],r['max_abs_diff'],r['status'])
    assert answer['status']=='PASS'

def collect(a,b):
    assert all(x.is_relative_to(N/'local') for x in (a,b)) and a!=b
    result=compare(a,b)
    if result['different']:
        print('difference',list(result['different'])[:20])
        raise ValueError('different runs')
    assert (a/'evidence/logs/offline.txt').is_file() and (a/'evidence/joint/check.json').is_file()
    save(N/'evidence/repeat.json',result)
    for k,v in result['hashes'].items():
        p=N/k
        if p.exists(): assert sha(p)==v,k
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(a/k,p)
    for key,case in [('minimal','simple'),('detailed','matched_mixed')]:
        shutil.copyfile(N/f'cases/{case}.json',N/f'configs/{key}.json')
    print('Identical files',len(result['hashes']))

if __name__=='__main__':
    assert __debug__
    if sys.argv[1]=='check': checks((N/'local'/sys.argv[2]).resolve())
    elif sys.argv[1]=='collect': collect(*[(N/'local'/x).resolve() for x in sys.argv[2:4]])
    elif sys.argv[1]=='inventory':
        result=inventory()
        print(result)
        save(N/'evidence/preservation.json',result)
    elif sys.argv[1]=='gates': gates()
    else: raise ValueError('check, collect, inventory or gates')

