"""No predictions. Validate template conversion, conflicts and read-only boundaries."""
from pathlib import Path
import sys, tempfile, json
from copy import deepcopy
from runner import N,A,O,sha,read,save
sys.path.insert(0,str(N))
import migrate as tool
if not __debug__:raise RuntimeError('Assertions required')
rows=[]
def test(name,criterion,expected,actual,good,negative=False):
    assert good,(name,expected,actual)
    assert all(r['id']!=name for r in rows)
    rows.append(dict(id=name,criterion=criterion,expected=expected,actual=actual,status='PASS',
                     negative=negative,error=expected if negative else None,
                     command='python -B -X utf8 tests/migration.py',layer='converter'))
def main():
    old=O/'configs'
    before={p.name:sha(p) for p in old.glob('*.json')}
    new_before={p.name:sha(p) for p in (N/'configs').glob('*.json')}
    with tempfile.TemporaryDirectory(dir=N/'local') as td:
        d=Path(td)
        for c in 'CDAB':
            for mode in tool.ROUTES:
                dest=d/('园区_'+c+'_'+mode)
                answer=tool.main(['--source',str(old/(c+'.json')),'--out',str(dest),'--policy',mode])
                assert read(dest/'migration.json')==answer
                cfg=read(dest/'scenario.json')
                actual={k:sha(dest/k) for k in ('scenario.json','device.json','plant.json')}
                assert actual==answer['sha256']
                ref=c+('_rated' if mode=='rated' else '')
                expected=read(N/'configs'/(ref+'.json'))
                for key in ('site','hardware'):
                    assert read(dest/cfg[key])==read(N/'configs'/expected[key]),(c,mode,key)
                    expected[key]=cfg[key]
                assert expected==cfg
                retired={v['path'] for v in answer['changes'] if v['status']=='retired'}
                assert retired=={'spec.control.'+x for x in tool.plant.RETIRED}
                assert {v['path'] for v in answer['changes'] if v['status']=='not_copied'}=={'runtime','stress.json','precision.json'}
                assert {v['path'] for v in answer['changes'] if v['status']=='derived'}=={'spec.control.'+x for x in tool.plant.ALIASES}
                test('migrate.'+c+'.'+mode,'R3.12','matches published template except file names',answer,
                     answer['status']=='VALIDATED_TEMPLATE' and answer['after']['effective_W']==(750 if mode=='preserve' else 1000))
        probe=d/'source';probe.mkdir()
        orig=read(old/'C.json')
        hw=read(old/orig['hardware'])
        site=read(old/orig['site'])
        path=probe/'demo.json'
        def config(device=hw,plant=site,head=orig):
            save(path,head);save(probe/orig['hardware'],device);save(probe/orig['site'],plant)
        def rejection(name,reason,policy='preserve',dest=None,rule='R3.01'):
            dest=dest or d/name
            snapshot={p.name:sha(p) for p in dest.iterdir()} if dest.exists() else None
            try:tool.migrate(path,dest,policy)
            except ValueError as e:
                assert (not dest.exists() if snapshot is None else snapshot=={p.name:sha(p) for p in dest.iterdir()})
                test('migrate.reject.'+name+'.'+policy,rule,reason,str(e),reason in str(e),True)
            else:raise AssertionError('accepted '+name)
        for mode in tool.ROUTES:
            for name in ('omitted','null','explicit'):
                variant=dict(hw,gpu_tdp_W=850,limit_W=None if name=='null' else 650)
                if name=='omitted':del variant['limit_W']
                variant['inference']=dict(hw['inference'],R_W=257)
                revised=deepcopy(site);revised['initial']['T_C']=revised['spec']['control']['initial_C']=25
                config(variant,revised)
                dest=d/('new_'+mode+name)
                response=tool.migrate(path,dest,mode)
                assert read(dest/'device.json')['inference']['R_W']==257 and read(dest/'plant.json')['initial']['T_C']==25
                assert response['before']['origin']==name
                want=name if mode=='preserve' else 'omitted'
                test('migrate.'+name+'.'+mode,'R2.05',want,response['after'],response['after']['origin']==want and
                     response['after']['effective_W']==(650 if want=='explicit' else 850))
            config(dict(hw,limit_W=0));rejection('bad_limit','hardware.limit_W',mode,rule='R2.05')
            for old_key in tool.plant.ALIASES:
                conflict=deepcopy(site);conflict['spec']['control'][old_key]+=1
                config(plant=conflict)
                rejection('conflict_'+old_key,'spec.control.'+old_key,mode,rule='R3.12')
        config()
        rejection('existing','output already exists',dest=d/'园区_C_preserve')
        empty=d/'empty';empty.mkdir()
        rejection('empty','output already exists',dest=empty)
        rejection('protected','protected output subtree',dest=N/'configs'/'do-not-create-migration')
        config(dict(hw,limit_W=None,gpu_tdp_W=None));rejection('missing','required for missing limit_W','rated')
        config(dict(hw,Rp_W=70));rejection('manual_residual','hardware.Rp_W')
        config(head=dict(orig,scenario_id='other/../../'));rejection('path','scenario_id')
        config(head=dict(orig,hours=0));rejection('wrong_layer','hours')
        config(head=dict(orig,hardware='../unsafe.json'));rejection('outside','local relative JSON')
        config(head=dict(orig,business_version='inconsistent'));rejection('version','binding business_version')
        config();rejection('policy','policy must be','auto')
        path.write_text('{"site":"x","site":"y"}','utf8');rejection('duplicate','duplicate JSON key')
    assert before=={p.name:sha(p) for p in old.glob('*.json')}
    assert new_before=={p.name:sha(p) for p in (N/'configs').glob('*.json')}
    output=dict(status='PASS',cases=rows,negative=sum(x['negative'] for x in rows),tests=len(rows),source_sha256=before,
                converter=sha(N/'migrate.py'),test=sha(Path(__file__)),no_forecast=True)
    save(A/'migration.json',output)
    print(json.dumps(dict(status=output['status'],tests=len(rows),negative=output['negative'],evidence=sha(A/'migration.json'))))
if __name__=='__main__':main()
