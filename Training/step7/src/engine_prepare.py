"""Rebuild pinned runtime tables and the Step6 compatibility layer. No old code is executed."""
from pathlib import Path
import argparse,csv,hashlib,json
from decimal import Decimal as D

def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def table(p,values):
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(values[0]),lineterminator='\n')
        w.writeheader();w.writerows(values)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--training',required=True,type=Path,help='fixed/Training')
    parser.add_argument('--out',required=True,type=Path,help='Fresh external directory')
    args=parser.parse_args()
    f=args.training.resolve();out=args.out.resolve()
    if out.is_relative_to(f) or out.exists() or not __debug__:raise ValueError('use new directory outside input and enable assertions')
    p=out/'parameters';q=out/'prototype';a=out/'audit'
    for path in (p,q,a):path.mkdir(parents=True)
    step6=f/'step6/exp_2/revision';gpu=f/'step4/revision/registry';cpu=f/'step5/revision/registry'
    sd=f/'step4/revision_2/results/m'
    evidence=[]
    def note(src,target,selection):
        evidence.append(dict(source='Training/'+src.relative_to(f).as_posix(),sha256=sha(src),
                        output=target.relative_to(out).as_posix(),output_sha256=sha(target),selection=selection))
    for old,new in [('core.py','core.py'),('plan.py','plan.py'),('schedule.py','schedule.py'),('run.py','legacy.py')]:
        src=step6/'prototype'/old
        blob=src.read_bytes()
        if old=='core.py':
            assert blob.count(b"BASE/'results'/name")==1
            blob=blob.replace(b"BASE/'results'/name",b"BASE/'parameters'/name")
        (q/new).write_bytes(blob)
        note(src,q/new,'运行期表路径改为 parameters' if old=='core.py' else '原字节兼容层')
    for name in ['frozen.csv','registry.csv','scale_windows.csv','rails.csv']:
        s=step6/'results'/name;(p/name).write_bytes(s.read_bytes());note(s,p/name,'原字节，沿用原范围')
    frozen=rows(p/'frozen.csv')
    g={(r['registry_id'],r['parameter']):r for r in rows(gpu/'parameters.csv')}
    c={(r['params_id'],r['parameter']):r for r in rows(cpu/'candidates.csv')}
    startup=[]
    for r in frozen:
        full=r['g_id'];base=full.removesuffix('_full')+'_headless'
        assert g[full,'base_W']['unit']=='W/card' and g[full,'base_W']['value']==r['card_W']
        assert D(r['G_W'])-D(r['card_W'])*4==D(r['wire_delta_W'])
        assert c[r['cp_id'],'full_W']['value']==r['Cp_W']
        if r['configuration'].startswith('LoRA'):
            cp='candidate.C3B300.LoRA.all'
            startup.append(dict(configuration=r['configuration'],gpu_id=base,
                   H_W_card=g[base,'base_W']['value'],d_s=g[base,'start_s']['value'],
                   e_Wh_card=g[base,'loss_Wh']['value'],cpu_id=cp,
                   first300_W=c[cp,'start300_W']['value'],body_W=c[cp,'body300_W']['value']))
    assert len(startup)==4
    table(p/'lora.csv',startup)
    note(gpu/'parameters.csv',p/'lora.csv','S01 LoRA 逐档 H、d、e，全样本。核九档 F')
    note(cpu/'candidates.csv',p/'lora.csv','LoRA 业务共用 C3B300，全样本。核九档 C1')
    jobfile=f/'step4/results/jobs.csv'
    ids={i['run_id']:'SD-%02d'%int(i['nodes']) for i in rows(jobfile)
         if i['source']=='S01' and i['task']=='SD' and i['gpu']=='H100' and int(i['active_cards'])==4*int(i['nodes'])}
    blocks=rows(sd/'templates.csv');profiles=rows(sd/'profiles.csv')
    assert len(profiles)==len({i['representative'] for i in blocks})==13
    for i in profiles:
        key=i['representative'];i['configuration']=ids[key]
        l=[b for b in blocks if b['representative']==key]
        assert len(l)==int(i['n_blocks']) and len(l)*300==int(i['complete_s'])
        assert all(int(b['start_s'])==n*300 and int(b['end_s'])==(n+1)*300 and D(b['level_W4'])>0 for n,b in enumerate(l))
    table(p/'profiles.csv',profiles)
    note(sd/'profiles.csv',p/'profiles.csv','显式代表，保留 W4 平台及用尽后回退值')
    note(jobfile,p/'profiles.csv','按完整编号验证 S01 业务、实装域和台数')
    (p/'templates.csv').write_bytes((sd/'templates.csv').read_bytes())
    note(sd/'templates.csv',p/'templates.csv','原字节，300 秒，单机 W4，禁止循环')
    table(a/'engine_parameters.csv',evidence)
    guard=dict(version='Step7/eb61b7c2',tables={t.name:sha(t) for t in sorted(p.glob('*.csv'))})
    (p/'version.json').write_bytes((json.dumps(guard,indent=2)+'\n').encode())
    print('RUNTIME',len(guard['tables']),'tables',len(profiles),'SD templates',len(blocks),'blocks')

if __name__=='__main__':main()
