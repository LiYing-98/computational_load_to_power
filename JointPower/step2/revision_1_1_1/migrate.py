"""Explicit, non-destructive OLD → REV template converter. No fitting or forecast."""
import argparse
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
import json,sys

REV=Path(__file__).resolve().parent
sys.path.insert(0,str(REV.parents[2]))
from JointPower.step2.revision_1_1_1.src import bridge, business, hosts, plant
from JointPower.step1.revision_1_3_2.src.schema import need,read

VERSION='JP2R-migration-1'
ROUTES=('preserve','rated')

def child(base,name):
    ref=Path(name)
    need(not ref.is_absolute() and ref.suffix.lower()=='.json' and
         (base/ref).resolve().is_relative_to(base),'template reference must be a local relative JSON file: '+name)
    return base/ref

def audit_inputs(binding,site,hw):
    """Lightweight validation; full workload admission remains with resolve/simulate."""
    scenario=binding['scenario_id']
    need(Path(scenario).name==scenario and (bridge.W/scenario).resolve().is_relative_to(bridge.W),
         'scenario_id must identify a registered workload')
    source=bridge.W/scenario
    refs=[source/'business/manifest.json',source/'binding.json',source/'business/inference_groups.csv',source/'inventory.csv']
    meta=read(refs[0]); facts=read(refs[1])
    for key in ('scenario_id','business_version','layout_version'):
        need(meta[key]==binding[key],'binding '+key)
    need(hw['business_version']==facts['business_version']==meta['business_version'],'hardware business_version')
    need(hw['sockets_placeholder'] is facts['sockets_placeholder'],'hardware sockets_placeholder')
    need(site['layout_version']==meta['layout_version'],'site layout_version')
    plant.normalize(site,meta['start'])
    groups=business.keyed(business.table(refs[2]),'group_id')
    business.validate_groups(SimpleNamespace(groups=groups,meta=meta),binding)
    for name,group in groups.items():
        hosts.deployment(binding,binding['groups'][name],name,hw,int(group['cards_per_instance']))
    inventory=business.keyed(business.table(refs[3],business.INVENTORY),'host_id')
    need(len(inventory)==site['n_hosts'] and sum(int(o['installed_gpus']) for o in inventory.values())==site['n_cards'],
         'site inventory')
    hosts.bind(hw,inventory)
    return {f.relative_to(source).as_posix():bridge.sha(f) for f in refs}

def migrate(source,out,policy):
    """Write the new named folder only after the entire conversion has been checked."""
    src=Path(source).resolve()
    dst=Path(out).resolve()
    need(type(policy) is str and policy in ROUTES,'policy must be preserve or rated')
    need(not dst.exists(),'output already exists; choose a new folder')
    need(dst.is_relative_to(REV) and dst!=REV,'output must be a new folder under REV')
    need(dst.relative_to(REV).parts[0].casefold() not in
         {'src','configs','reports','contracts','results','audit','tests','logs','review','jointpower_step2_revision_执行包'},
         'protected output subtree; choose a new scenario folder')
    need(src.is_file() and src.suffix.lower()=='.json','source must be a binding JSON file')
    _,cfg=bridge.opt(src)
    paths={'binding':src,'hardware':child(src.parent,cfg['hardware']),'site':child(src.parent,cfg['site'])}
    stamps={k:dict(file=p.relative_to(src.parent).as_posix(),sha256=bridge.sha(p)) for k,p in paths.items()}
    raw=read(paths['hardware'])
    old=hosts.normalize(raw) # Never hide an invalid explicit limit, even if switching to rated.
    hw=deepcopy(raw)
    try:
        site,record=plant.migrate(read(paths['site']))
    except (AttributeError,KeyError,TypeError) as exc:
        raise ValueError('site requires initial and spec.control objects: '+str(exc)) from exc
    if policy=='rated':
        for name in ('limit_W','limit_basis'):
            if name in hw:
                record.append(dict(path='hardware.'+name,status='removed',raw=hw.pop(name),
                                   reason='rated explicitly selected; use target per-card TDP'))
    active=hosts.normalize(hw)
    stamps_workload=audit_inputs(cfg,site,active)
    new=dict(cfg,hardware='device.json',site='plant.json')
    names={new['hardware']:hw,new['site']:site,'scenario.json':new}
    for name in ('hardware','site'):
        record.append(dict(path=name,raw=cfg[name],effective=new[name],status='renamed'))
    for k,v in [('stress.json','no experiment selected during migration; supply validated revision design separately'),
                ('precision.json','revision uses its pinned professional vocabulary and aliases'),
                ('runtime','set run name, duration, recovery cuts, detail and cache explicitly on the new run')]:
        record.append(dict(path=k,status='not_copied',reason=v))
    def limit(p):
        r=hosts.rates(p)
        return dict(origin=p['limit_origin'],source=r['limit_source'],effective_W=r['limit_W'],label=p['limit_basis'])
    receipt=dict(version=VERSION,status='VALIDATED_TEMPLATE',policy=policy,scope='static migration only',formal=False,
                 scenario_id=cfg['scenario_id'],source=stamps,workload=stamps_workload,changes=record,
                 before=limit(old),after=limit(active),inputs=['scenario.json','device.json','plant.json'])
    for k,p in paths.items():need(stamps[k]['sha256']==bridge.sha(p),'source changed: '+k)
    buffers={k:(json.dumps(v,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode() for k,v in names.items()}
    dst.mkdir(parents=True,exist_ok=False)
    for k,data in buffers.items():
        with (dst/k).open('xb') as f:f.write(data)
        need(read(dst/k)==names[k],'migrated JSON readback: '+k)
    receipt['sha256']={k:bridge.sha(dst/k) for k in names}
    # The sidecar is written last. An incomplete destination without a receipt is not a completed migration.
    with (dst/'migration.json').open('x',encoding='utf8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
    return receipt

def main(args=None):
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument('--source',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--policy',required=True,choices=ROUTES)
    argv=sys.argv[1:] if args is None else args
    flags=[arg.partition('=')[0] for arg in argv if arg.startswith('--')]
    if len(set(flags))!=len(flags):p.error('duplicate option')
    a=p.parse_args(argv)
    return migrate(a.source,a.out,a.policy)

if __name__=='__main__':
    try:print(bridge.dump(main()))
    except (ValueError,KeyError,TypeError,OSError) as e:
        print(bridge.dump(dict(status='FAIL',reason=str(e))),file=sys.stderr)
        sys.exit(1)
