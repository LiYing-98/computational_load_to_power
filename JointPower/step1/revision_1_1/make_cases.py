"""Keep original cases byte-exact. Derive only the requested daily counterfactuals."""
from inventory import N,J,sha,digest,js,write,rows,table,local
import shutil,sys
from pathlib import Path

ORIGINAL=['mini_2h']+sorted('within_day artifact mixed no_job_off no_job_idle borrowed equal_execution unloaded missing_key empty_features weather_gap'.split())
PARENTS={'online_only':'no_job_off','batch_only':'no_job_off','p0015_full':'mixed'}
ALL=ORIGINAL+list(PARENTS)
def source(k):
    return J/('sources/kit/fixtures' if k=='mini_2h' else 'cases')/k
def hashes(p):
    return {f.relative_to(p).as_posix():sha(f) for k in ('business','site') for f in sorted((p/k).rglob('*')) if f.is_file()}
def build(dest):
    root=local(dest)
    root.mkdir(parents=True,exist_ok=False)
    ledger={}
    for name in ALL:
        p=root/name
        parent=PARENTS.get(name,name)
        src=source(parent)
        initial=hashes(src)
        for k in ('business','site'): shutil.copytree(src/k,p/k)
        assert initial==hashes(p)
        mf=p/'business/manifest.json'
        m=js(mf)
        changes=[]
        def change(entry,field,value,location):
            if entry.get(field)!=value:
                changes.append(dict(location=location,field=field,old=entry.get(field),new=value))
                entry[field]=value
        if name in PARENTS:
            change(m,'scenario_id','JP11_'+name,'business/manifest.json')
            write(mf,m)
            catalog=p/'site/power_catalog.json'
            c=js(catalog)
            for k in ['inference_groups','inference_load']:
                f=p/'business'/(k+'.csv')
                data=rows(f)
                for r in data:
                    key=k+'/'+r['group_id']+'/'+r['start']
                    if name=='p0015_full' and r['group_id']!='A':continue
                    if k=='inference_groups':
                        if name=='p0015_full':
                            assert r['cards_per_instance']=='4' and r['instances']=='2'
                            change(r,'ref_id','P0015',key)
                        else:
                            change(r,'pool_mode',name,key)
                            if name=='batch_only':
                                dep='JP11_BATCH_'+r['deployment_id']
                                change(r,'deployment_id',dep,key)
                                change(c.setdefault('batch_transfer',{}),dep,
                                     'Synthetic dedicated batch. Same service, GPU, cards and reference throughput as online. Balanced instances. Unvalidated curve transfer.',
                                     'site/power_catalog.json/batch_transfer')
                    else:
                        t='1' if name=='p0015_full' else r['rho_exec']
                        for field,value in zip(['rho_online_exec','rho_batch_exec','rho_exec'],('0',t,t) if name=='batch_only' else (t,'0',t)):
                            change(r,field,value,key)
                table(f,data)
            if name=='batch_only':write(catalog,c)
        ledger[name]=dict(scenario_id=m['scenario_id'],parent=src.relative_to(J).as_posix(),parent_digest=digest(initial),changes=changes,
                          input_sha256=hashes(p),input_digest=digest(hashes(p)),generator_sha256=sha(Path(__file__)))
    assert len({r['scenario_id'] for r in ledger.values()})==len(ALL)
    write(root/'origins.json',ledger)
    print('Prepared',len(ledger),'scenarios')
if __name__=='__main__':build(sys.argv[1])
