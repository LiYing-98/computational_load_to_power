import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from semantic import *
def verify():
    log=process('path11','tests/path11.py',[])
    D=A/'path11';out={};ids=set();ref=first(D/'reference/cold')
    for v in ('reference','concurrency','temp','masked','cap','R'):
        d=D/v;sel=read(d/'resolve.json')
        seq=64 if v=='concurrency' else 128;T=25 if v=='temp' else 24
        limit=650 if v=='cap' else 750;r=250 if v=='R' else 150;m=720 if v=='masked' else 700
        def add(step,**kw):out['PAR-08/'+v+'.'+step]=kw
        k=sel['k'];close(k,.959927975 if seq==64 else .960649637,v+' B3')
        val=sel['sel']['values']
        need(val['x_p5_max_num_seqs_per_gpu']==seq/2 and val['x_deployment_max_num_seqs']==seq,v+' feature')
        cfg=read(d/'研究园区.json');h=read(d/'device.json');s=read(d/'plant.json')
        need(cfg['profiles']['P0399']['features']['x_deployment_max_num_seqs']==seq and s['initial']['T_C']==T and h['training']['source_gpu_tdp_W']==m and h['limit_W']==limit and h['inference']['R_W']==r,v+' configuration')
        add('resolve',ratio=k,per_gpu=seq/2,initial=T,source_W=m,limit_W=limit,residual_W=r,change=sel['changes'],sha=sha(d/'resolve.json'))
        queries={}
        for mode in ('cold','warm','resume'):
            p=d/mode;u=first(p);bn=read(p/'binding.json');zz=read(p/'summary.json')
            lock=bn['lock'];rid=lock['id'];stamp=read(p/'complete.json');qf=d/(mode+'_query.json');q=read(qf)
            need(rid not in ids and rid==stamp['run_id']==q['run_id']==zz['run_id'] and lock['cuts']==[450] and lock['run']==v+'_'+mode,v+' identity');ids.add(rid)
            need(all(sha(p/name)==hsh for name,hsh in read(p/'seal.json').items()) and sha(p/'seal.json')==stamp['seal'],v+' seal')
            need(' '.join(map(str,[v,mode,k,float(u['server_kW']),sha(p/'seal.json'),sha(qf)])) in log['stdout'].splitlines(),v+' log')
            for n,f in [('binding','研究园区.json'),('hardware','device.json'),('site','plant.json')]:need(sha(d/f)==lock['inputs'][n],v+' '+f)
            led=read(p/'effective.json');need(led['run_id']==rid and sha(p/'effective.json')==q['ledger_sha256'],v+' query ledger')
            for key,w in [('features.x_deployment_max_num_seqs',seq),('features.x_p5_max_num_seqs_per_gpu',seq/2),('hardware.training.source_gpu_tdp_W',m),('hardware.limit_W',limit),('hardware.inference.R_W',r),('site.initial.T_C',T)]:
                slots=[a for a in led['rows'] if a['path'].endswith(key) and (not key.startswith('features') or a.get('group')=='Mixed')]
                need(slots and all(a['effective']==w and a['adopted']==w and a['run_id']==rid for a in slots),v+' ledger '+key)
                if key.startswith('features.x_deployment'):need(slots[0]['original']==128,v+' original')
            need(read(p/'selection.json.gz')['Mixed']['values']==val and bn['initial']['T_C']==T and bn['profile']['training']['source_gpu_tdp_W']==m,v+' binding')
            need([a['overlap_s'] for a in q['segments']]==[450,450],v+' query')
            for f in ['server_kW','center_kW','train_pre_kW','train_gpu_kW','infer_gpu_kW','infer_residual_kW','train_residual_kW','T0_C']:
                close(float(q['segments'][0]['record'][f]),float(u[f]),v+' query '+f)
            need(read(p/'input.json')['cache_hit']==(mode!='cold'),v+' cache')
            need(read(p/'timing_0.json')['calls']['L']>0 and read(p/'timing_0.json')['calls']['B_batch']>0,v+' model calls')
            need((p/'timing_450.json').exists()==(mode=='resume'),v+' restart')
            close(float(u['server_kW']),11.600229788408623+13*(limit-750)/1000+4*(r-150)/1000,v+' 13 caps and four hosts')
            close(float(u['T0_C']),T,v+' temperature')
            if T==25:
                qavg=sum(float(i['record']['center_kW'])*i['overlap_s'] for i in q['segments'])/900
                close(qavg,15.045965,v+' 900-s mean',1e-6)
                close(qavg,float(rows(p/'quarter.csv')[0]['center_kWh'])*4,v+' integrated power')
                close(qavg,first(D.parent/'core/raw/initial/run') and float(first(D.parent/'core/raw/initial/run')['center_kW']),v+' same duration')
            close(float(u['train_pre_kW']),float(ref['train_pre_kW'])*700/m,v+' pre-limit')
            need(float(u['train_pre_kW'])>5*limit/1000 and (int(u['train_capped_s'])+int(u['infer_capped_s']))==13*450,v+' cap count')
            for f,goal in [('train_gpu_kW',5*limit/1000),('infer_gpu_kW',8*limit/1000),('train_residual_kW',2*r/1000),('infer_residual_kW',2*r/1000)]:close(float(u[f]),goal,v+' '+f)
            for file in ['segments.csv.gz','quarter.csv','hour.csv','day.csv','month.csv']:need(sha(d/'cold'/file)==sha(p/file),v+' physical '+file)
            add(mode,run=rid,cache_hit=mode!='cold',T=T,server_kW=float(u['server_kW']),center_kW=float(u['center_kW']),train_pre_kW=float(u['train_pre_kW']),train_gpu_kW=float(u['train_gpu_kW']),ledger=q['ledger_sha256'],seal=stamp['seal'])
            queries[mode]=sha(qf)
        add('query',digests=queries,overlap=[450,450])
        add('export',center_kWh=zz['center_kWh'],events=sha(p/'segments.csv.gz'),quarter=sha(p/'quarter.csv'),max_error=0)
    need(set(out)=={k for k in read(P/'delta.json') if k.startswith('PAR-08/')},'path membership')
    return dict(status='PASS',cases=out)
if __name__=='__main__':
    z=verify();f=A/'path11/check.json'
    if '--record' in sys.argv:stable111.save_text(f,json.dumps(z,ensure_ascii=False,indent=1),'utf8')
    else:need(exact(z,read(f)),'path report')
    print('PAR-08',len(z['cases']))

