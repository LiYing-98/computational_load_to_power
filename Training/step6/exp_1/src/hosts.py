"""Rejoin the project EPA controls to the raw product record, without filling missing options."""
from common import *
from decimal import Decimal as D,InvalidOperation
def same(a,b):
    if a==b:return True
    try:return D(str(a))==D(str(b))
    except InvalidOperation:return False
def run():
    raw=R3/'evidence/host_raw/epa.json';h=F/'Node/step3/parameters/host_control.csv';d=rows(h)
    db=read(raw);base={str(v['pd_id']):v for v in db}
    assert len(base)==len(db) and len(d)==len({(v['pd_id'],v['configuration'])for v in d})==969
    rules={'processor':'processor_model_name_#','n_cpu':'installed_processors_for_#','n_dimm':'installed_num_dimms_for_#','memory_GB':'installed_memory_for_#_gb','n_ssd':'num_solid_state_drives_ssds_#','n_hdd':'number_rotational_drives_#','n_psu':'num_power_supplies_for_#','psu_redundant':'#_redundant_power_supply','liquid_delivery':'liquid_cooling_capability_enabled_on_shipment','sert_idle_W':'sert_idle_measurement_watts_#','psu_rating_W':'power_supply_rated_output_#_w','n_redundant':'number_of_psu_for_redundancy_#'}
    flags={k['reference_id']:k['issue_code']for k in rows(R3/'audit/host_revision_flags.csv')}
    data=[];errors=[];count=collections.Counter();apa=[];done=set()
    for t in d:
        x=t['pd_id'];c=t['configuration'];ref=t['reference_id'];v=base[x]
        suffix=(c if c=='typical_or_single'else c+'_end_performance')+'_configuration'
        miss=[]
        for k,key in rules.items():
            field=key.replace('#',suffix);origin=str(v.get(field,'')).strip();target=t[k].strip()
            clear=same(origin,target);count[k,('match'if target else 'both_absent')if clear else 'different']+=1
            if not clear:errors.append(dict(ref=ref,field=field,original=origin,control=target))
            if not target:miss.append(k)
        o=[]
        for j in range(1,4):
            tag='apa_'+str(j)+'_';name=v.get(tag+'model_name','');model=v.get(tag+'model_number','')
            if 'H100' in (name+' '+model).upper():
                o.append(str(j))
                if (x,j)not in done:
                    done.add((x,j))
                    apa.append(dict(pd_id=x,brand=t['brand_name'],model=t['model_name'],option=j,name=name,number=model,
                        reported_idle_W=v.get(tag+'reported_idle_power_watts_'),source_id='HW',field=tag+'reported_idle_power_watts_',unit='W as filed',
                        eligibility='reported option only; no inventory proof; not a training difference',SXM_explicit='SXM' in (name+model).upper()))
        same_cpu=bool(re.search(r'\bEPYC\s+9554\b',t['processor'],re.I))and D(t['n_cpu'])==2
        opted=int(t['n_options'])>0
        assert opted==(t['H_by_rule']=='True')==(t['class']=='rack_declared_APA_removed_by_rule')
        assert (same(t['H_by_protocol_W'],t['sert_idle_W']) if opted else not t['H_by_protocol_W'])
        data.append(dict(**{k:t[k]for k in ['reference_id','pd_id','configuration','platform','brand_name','model_name','class','H_by_protocol_W',*rules]},
                dual9554=same_cpu,APA_H100_positions='|'.join(o),orderable_option_seen=bool(o),missing='|'.join(miss),previous_issue=flags.get(ref,''),
                confirmed_inventory=t['test_inventory_confirmed'],same_XD665=bool(re.search('XD665',t['model_name']+t['model_number'],re.I)),training_match=False))
    assert not errors,errors[:3]
    table('audit/epa_fields.csv',[dict(column=k,source_field_template=s,match=count[k,'match'],both_absent=count[k,'both_absent'],different=count[k,'different'])for k,s in rules.items()])
    table('results/epa_keys.csv',data);table('results/h100_options.csv',apa)
    selected=[x for x in data if x['dual9554']];assert len(selected)==2
    table('results/dual9554.csv',selected)
    groups=[('all',data),('H conditional',[x for x in data if x['H_by_protocol_W']]),('H100 mentioned on product',[x for x in data if x['APA_H100_positions']]),('2 x EPYC 9554',selected),('2 x EPYC 9554 and H100 option',[x for x in selected if x['APA_H100_positions']]),('XD665',[x for x in data if x['same_XD665']])]
    out=[dict(filter=k,configurations=len(sub),product_ids=len({x['pd_id']for x in sub}),platforms=len({x['platform']for x in sub}),with_H=sum(bool(x['H_by_protocol_W'])for x in sub),prior_flags=sum(bool(x['previous_issue']) for x in sub),confirmed_training=0)for k,sub in groups]
    table('results/epa_support.csv',out)
    save('audit/epa.json',dict(raw_sha256=sha(raw),control_sha256=sha(h),product_records=len(base),options=len(apa),SXMs=sum(r['SXM_explicit']for r in apa),columns_checked=len(rules),prior_flagged=len(flags),issues=len(errors)))
    print(len(apa),sum(r['SXM_explicit']for r in apa))
if __name__=='__main__':run()
