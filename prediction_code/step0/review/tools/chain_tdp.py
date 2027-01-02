"""Independent, one-factor sensitivity check for exposure labels. Only synthetic B one-hour inputs."""
import argparse,sys,os,shutil,gzip
from pathlib import Path
from copy import deepcopy
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from chain import now,read,save,check,sha,equalize,REV

def probe(tag,gpu,cpu):
    start=now();cfg=OUT/tag/'config';cfg.mkdir(parents=True)
    conf=read(T/'B.json')
    check(conf['groups']['G01']['L']=='L0' and conf['groups']['G01']['B']=='B0' and conf['site']=='site_B.json' and conf['hardware']=='hosts_B.json','B witness')
    for f in ('B.json','site_B.json'):shutil.copyfile(T/f,cfg/f)
    h=read(T/'hosts_B.json')
    check(h['formal'] is False and h['limit_W']==750 and h['gpu_tdp_W']==1000 and h['cpu_tdps_W']==[360,360],'B hardware witness')
    h.update(gpu_tdp_W=gpu,cpu_tdps_W=cpu,limit_basis='Synthetic sensitivity only. Fixed cap 750 W per card. No performance feedback.',
             hardware_source='Phase 0 sensitivity. Synthetic B configuration. Ratings are test inputs, not measured specifications.')
    save(cfg/'hosts_B.json',h)
    f=OUT/tag/'result'
    z=jp.simulate_annual(ROOT/'Workload/step2/results/B_leap_2040',cfg/'B.json',f,hours=1,run='tdp_review',cache=OUT/'business_index')
    complete=read(f/'complete.json');seal=read(f/'seal.json')
    check(z['run_id']==complete['run_id'] and complete['seal']==sha(f/'seal.json') and all(sha(f/k)==v for k,v in seal.items()),'seal')
    tr=read(f/'training.json')
    check(z['formal'] is False and z['energy_complete'] and z['limit_W']==750 and tr['calls']==tr['statistics']['all']['jobs']==z['active_gpu_s']==0,'exposure')
    with gzip.open(f/'training.csv.gz','rb') as g:check(g.read(1)==b'','unexpected training table')
    ledger={r['path']:{k:r[k] for k in ('status','consumer','effective','model_used')} for r in read(f/'effective.json')['rows'] if r['path'] in ('hardware.cpu_tdps_W.0','hardware.cpu_tdps_W.1','hardware.gpu_tdp_W')}
    check(len(ledger)==3 and all(a['status']=='used' and a['consumer']=='train.predict / train.transfer' for a in ledger.values()),'check whether ledger issue persists')
    return dict(tag=tag,start_utc=start,end_utc=now(),run_id=z['run_id'],gpu_tdp_W=gpu,cpu_tdps_W=cpu,
         hardware_sha256=sha(cfg/'hosts_B.json'),seal_sha256=complete['seal'],effective_sha256=seal['effective.json'],
         table_sha256=seal['training.csv.gz'],training_calls=tr['calls'],training_gpu_s=z['active_gpu_s'],ledger=ledger,
         center_kWh=z['center_kWh'],pue=z['pue'],quarter_sha256=seal['quarter.csv'],segment_sha256=seal['segments.csv.gz']),z

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for k in ('root','annual','out','review'):a.add_argument('--'+k,type=Path,required=True)
    p=a.parse_args();ROOT=p.root.resolve();OUT=p.out.resolve();T=p.annual.resolve()/'cfg/A_L0_B0';REVIEW=p.review.resolve()
    check(not sys.flags.optimize,'optimized execution')
    OUT.mkdir(parents=True,exist_ok=False)
    for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
    sys.path.insert(0,str(ROOT))
    from JointPower.step2 import revision_1_1_1 as jp
    check(Path(jp.__file__).resolve()==ROOT/REV/'__init__.py','backend')
    evidence=[];reference=None
    for tag,gpu,cpu in [('base',1000,[360,360]),('gpu',900,[360,360]),('cpu0',1000,[315,360]),('cpu1',1000,[360,315])]:
        r,z=probe(tag,gpu,cpu)
        if reference:
            r['max_abs_summary_error']=max(equalize(z,reference).values())
            check(r['quarter_sha256']==evidence[0]['quarter_sha256'] and r['segment_sha256']==evidence[0]['segment_sha256'],'quarter/segment sensitivity')
        else:reference=z
        evidence.append(r)
    check(len({x['run_id'] for x in evidence})==len({x['hardware_sha256'] for x in evidence})==4,'unique input and run')
    msg=dict(backend=REV,interpreter=sys.version.split()[0],execution='live',command='python -I -B -X utf8 tools/chain_tdp.py --root LAB --annual ANNUAL --out OUT --review REVIEW',
             identity='B first hour, L0+B0, explicit limit 750 W, no active training, synthetic target ratings',
             expected='Without training the frozen training transfer must not change energy. Compare physical results independently from usage labels.',
             numerical='PASS',observation='4 组实算均无训练作业，训练预测调用为零。逐一改变目标 GPU 或任一 CPU 插槽额定功率，刻钟及事件段摘要不变，额定功率台账仍标注 used 和训练消费者。仅在此情景提示追溯标签与实际暴露的区分。',
             records=evidence,exit_code=0)
    save(REVIEW/'evidence/chain/tdp_probe.json',msg)
    print(msg['observation'])

