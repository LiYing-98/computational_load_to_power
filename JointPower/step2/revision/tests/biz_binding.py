"""Actual revised adapter. All malformed business files are temporary fixtures with refreshed indexes."""
from pathlib import Path
from copy import deepcopy
import json,csv,shutil,tempfile,sys
N=Path(__file__).resolve().parents[1];R=N.parents[2];A=N/'audit/biz'
sys.path.insert(0,str(R))
from JointPower.step2.revision.src import bridge as bp, business as bus, profiles
from JointPower.step2.revision import inspect_inputs
from JointPower.step1.revision_1_3_2.src import gpu
need=bus.need
CASES=[]
def save_json(f,data):f.write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding="utf8")
def proof(tag,expected,actual,criterion='R3.04',negative=False,**extra):
    need(expected==actual,f'{tag}: saw {actual!r}, expected {expected!r}')
    CASES.append(dict(id='biz.'+tag,criterion=criterion,expected=expected,actual=actual,status='PASS',
                      negative=negative,command='python -B -X utf8 tests/biz_binding.py',**extra))
def reject(tag,token,cb,criterion='R3.04',**extra):
    try:cb()
    except ValueError as e:
        need(token in str(e),f'{tag}: expected {token}, got {e}')
        proof(tag,'reject: '+token,'reject: '+token,criterion,True,error=type(e).__name__,detail=str(e).replace(str(R),'ROOT'),**extra)
        return
    raise ValueError('accepted: '+tag)
def fixture(work,path,tag,updates):
    s=work/tag;s.mkdir()
    for name in ('business_index.csv','binding.json','inventory.csv'):shutil.copyfile(path/name,s/name)
    shutil.copytree(path/'business',s/'business')
    for file,old,new in updates:
        f=s/file
        b=f.read_bytes()
        need(old.encode() in b, 'bad fixture anchor '+tag)
        f.write_bytes(b.replace(old.encode(),new.encode()))
    idx=s/'business_index.csv'
    with idx.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    for r in rows:
        p=s/'business'/r['file']
        r.update(bytes=p.stat().st_size,sha256=bus.sha(p))
    bp.write(idx,rows)
    return s

def run(work):
    src=bp.W/'C_crossday'; p,c=bp.opt('C')
    b,C,P,cfg=bp.data('C',src)
    original=bp.read(A/'old_binding.json')
    for name in ['model_path','power_key']:
        old=original[name]
        proof('old.'+name,True,old['same_bound_devices'] and old['same_host_counters'] and old['same_host_rates']
              and old['input_digest_changed'],mutation=[old['from'],old['to']],evidence='audit/biz/old_binding.json',
              observed_W=old['inactive_W'],B3=old['B3'],stage='old reproduction only')
    proof('business_identity',True,b.meta['business_version']==c['business_version']==P['business_version']==b.binding['business_version'],
          fingerprint=b.fingerprint,routing=b.receipt['routing'])
    # Probe both asymmetric and synchronised unknown selectors. The card key has no duplicate
    # upstream field. Its second side is the hardware lookup states_W.<role>.
    route=('business/inference_groups.csv','artifact','unsupported_path')
    side=('binding.json','artifact','unsupported_path')
    state=('business/card_states.csv','pending_inactive','explicit_other_inactive')
    mismatched=('business/card_states.csv','pending_inactive','pending_bare')
    q=bp.read(p.parent/c['hardware'])
    q['states_W']['explicit_other_inactive']=601
    save_json(work/'new_HW.json',q)
    local=deepcopy(c)
    local['site']=str(p.parent/c['site']);local['hardware']='new_HW.json'
    save_json(work/'new_design.json',local)
    cases=[
       ('model_path.group',[route],'binding group'),
       ('model_path.binding',[side],'binding group'),
       ('model_path.both',[route,side],'model_path='),
       ('power_key.source',[state],'power_key='),
       ('power_key.mismatch',[mismatched],'power_key='),
       ('power_key.both',[state],'power_key='),
       ('power_key.template',[],'explicit_other_inactive'),
       ('sockets_placeholder',[('binding.json','false','true')],'sockets_placeholder'),
       ('binding.unknown',[('binding.json','"status":','"power_key":"other", "status":')],'power_key'),
       ('template.unknown',[('business/training_jobs.csv','pending_training_5','other_5')],'template N'),
       ('template.wrong_origin',[('business/training_jobs.csv',',scenario,',',ad_hoc,')],'template_source'),
       ('groups.alias',[('business/inference_groups.csv','deploy_Live','deploy_Mixed')],'deployment_id conflict'),
       ('instance.unknown_host',[('business/inference_slots.csv','H03','H99')],'inference allocation'),
       ('hardware.other',[('business/hosts.csv','scenario_gpu','A100'),('inventory.csv','scenario_gpu','A100')],'conflict gpu_model'),
       ('hardware.profile_only',[('binding.json','pending_profile','other')],'profile keys'),
       ('manifest.unknown',[('business/manifest.json','"timezone":','"extra":2,"timezone":')],'extra'),
       ('manifest.invalid_window_type',[('business/manifest.json','900','900.0')],'manifest window_s'),
    ]
    for key,changes,why in cases:
        s=fixture(work,src,key,changes)
        param=work/'new_design.json' if key in ('power_key.both','power_key.template') else 'C'
        reject(key,why,lambda:bp.data(param,s),changes=changes,template=str(param).split('/')[-1].split('\\')[-1],
               input_index=bus.sha(s/'business_index.csv'),binding=bus.sha(s/'binding.json'))
    for name in ('A','B','C','D'):
        cx=bp.opt(name)[1]
        raw=bus.Business(bp.W/cx['scenario_id'])
        bus.validate_groups(raw,cx)
        proof(name+'.registry',set(raw.groups)==set(cx['groups']),True,registered=raw.receipt['routing'],
              binding=raw.binding,source_sha256=raw.fingerprint)
        if name=='A': a,ac=raw,cx
        if name=='B':
            reject('cross_G01','instance width G01',lambda:bp.view(a,p,dict(ac,groups=cx['groups'],profiles=cx['profiles'])),
                   original=ac['groups'],other=cx['groups'],business_ids=[a.binding['business_version'],raw.binding['business_version']])
    # The exact production routes are exercised, not just selector enumeration.
    def consumption(test):
        orig=deepcopy(test)
        for field in ('hardware','site'):
            orig[field]=str((p.parent/orig[field]).resolve())
        path=work/'copy.json';save_json(path,orig)
        b1,C1,P1,v=bp.data(path,b.source)
        first=bp.section(b1,C1,P1,0,1)
        chosen=bp.jp.resolve_models(first['config'],first['schedule'])
        _,receipts,groups,calls=profiles.estimate(b1,C1,v,chosen,1)
        facts={}
        for r in receipts:
            group=r['group']
            facts[group]=dict(L=r['L'],B=r['B'],card_group_W=r['used_W'],k=r['k_raw'],
                              ref_W=r['ref_W'],precap_W=r['precap_W'],concurrency=C1['deployments'][group]['features']['x_deployment_max_num_seqs'],
                              L_model=r['fit_id'],B_model=r['ratio_id'])
        return facts,calls
    base,calls=consumption(c)
    for field,value in [('L','L0'),('B','B0'),('profile','P0399_copy')]:
        tag='groups.'+field
        before=c['groups']['Live'][field]
        target='concurrency' if field=='profile' else field
        proof(tag+'.baseline',128 if field=='profile' else before,base['Live'][target],criterion='R3.02',raw=before,observed=base,calls=calls)
        patch=deepcopy(c);patch['groups']['Live'][field]=value
        if field=='profile':
            profile=patch['profiles'][value]=deepcopy(c['profiles']['P0399'])
            profile.update(source_row='P0399')
            profile['features']['x_deployment_max_num_seqs']=64
        facts,counts=consumption(patch)
        need(all(facts[k]==base[k] for k in ('Mixed','Batch')),tag+' shared profile leak')
        proof(tag+'.change',64 if field=='profile' else value,facts['Live'][target],criterion='R3.02',
              raw=value,observed=facts,calls=counts)
        patch=deepcopy(c);patch['groups']['Live'][field]='not_registered'
        reject(tag+'.invalid','groups.Live.'+field,lambda:bp.view(b,p,patch),'R3.02',raw='not_registered')
        del patch['groups']['Live'][field]
        reject(tag+'.omitted','missing=',lambda:bp.view(b,p,patch),'R3.02')
    for field in ('features_key','ref_id','deployment_id','service_id','pool_mode'):
        patch=deepcopy(c);patch['groups']['Live'][field]='other'
        reject(field+'.conflict','deployment conflict Live/'+field,lambda:bp.view(b,p,patch),raw='other')
        del patch['groups']['Live'][field]
        reject(field+'.missing','missing=',lambda:bp.view(b,p,patch))
    for field in ('L','B'):
        patch=deepcopy(c);patch['profiles']['P0399'][field]=c['groups']['Live'][field]
        reject(field+'.duplicate','L/B permitted only',lambda:bp.view(b,p,patch),'R3.02')
    for field,value in [('limit_W',500),('actions',[]),('weather','alternative'),('hours',1),('stress','low'),('emit_host_power',True)]:
        f=work/'bad.json';save_json(f,dict(c,**{field:value}))
        reject('wrong_level.'+field,field,lambda:bp.data(f,src),'R3.02',raw=value,
               ignored_by_old=original['unknown_top_keys']['single_key_section_equal'][field])
    for field,value in [('scenario_id','foreign'),('layout_version','x'),('business_version','wl_x')]:
        reject('foreign.'+field,'binding '+field,lambda:bp.view(b,p,dict(c,**{field:value})),raw=value)
    for field in ('hardware','site'):
        new=work/(field+'.json')
        template=bp.read(p.parent/c[field])
        prop,prev,after=('limit_W',750,650) if field=='hardware' else ('eta_IT',0.95,0.90)
        save_json(new,dict(template,**{prop:after}))
        patch=dict(c,**{field:str(new)})
        alt,altP=bp.view(b,p,patch)
        def effective(q,h):
            return bp.hosts.rates(h)[prop] if field=='hardware' else q['site'][prop]
        proof(field+'.baseline',prev,effective(C,P),'R3.01',source_file=c[field])
        proof(field+'.change',after,effective(alt,altP),'R3.01',source_file=new.name,changed_key=prop)
        for mode in ('omitted','invalid'):
            patch=deepcopy(c)
            if mode=='invalid':patch[field]=False
            else:del patch[field]
            save_json(f,patch)
            reject(field+'.'+mode,field,lambda:bp.opt(f),'R3.01')
    for field in ('source','sha256','version'):
        save_json(f,dict(c,**{field:'wrong'}))
        reject('locked.'+field,'binding version' if field=='version' else 'unregistered source',lambda:bp.opt(f),'R3.01')
    for mode,notes in [('baseline',{'project':'test'}),('change',{'project':'other'}),('omitted',None),('invalid',{'numeric':10})]:
        save_json(f,c if notes is None else dict(c,notes=notes))
        if mode=='invalid':reject('notes.'+mode,'notes:',lambda:bp.opt(f),'R3.01')
        else:
            q=bp.opt(f)[1]
            same=bp.view(b,p,q)[0]==C
            need(same,'metadata altered physical config')
            proof('notes.'+mode,notes,q.get('notes'),'R3.01',same_physical_view=same)
    save_json(A/'binding.json',dict(status='PASS',cases=CASES,production={k:bus.sha(N/'src'/k) for k in ['business.py','bridge.py','hosts.py','profiles.py','plant.py']}))
    print('PASS',len(CASES),'binding cases',sum(i['negative'] for i in CASES),'specified refusals')
if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=N/'local') as tmp:
        run(Path(tmp))

