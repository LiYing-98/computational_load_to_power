"""Build the web review CSV and compare every output branch against the locked release."""
from common3 import *

def build():
    main='reference_id seed_id physical_config family model accelerator board cards state N_port statistic unit grade evidence_type reference_type estimate value_kind N_b_W low_W high_W lower_exclusive_W N0_W can_use_N0 B_method can_derive_B can_connect_gpu source_id url locator limitations'
    extra='scope node_count npu_per_node cpu cpu_count dram_GB memory_type driver policy installed_confirmed psu psu_W psu_label factory_psu rerun_psu missing_N0'
    sub='G_b_W B_b_W B_summary_W C_b_W R_summary_W DRAM_W B_gap'
    parts={r['reference_id']:r for r in read('parameters/non_gpu.csv')}
    rows=[]
    for r in read('parameters/whole.csv'):
        b=parts[r['reference_id']]
        z={k:r[k]for k in main.split()}
        z.update({k:b[k] for k in sub.split()})
        z.update({k:r[k] for k in extra.split()})
        rows.append(z)
    out('analysis_reference.csv',rows)
    pools=defaultdict(list)
    with (R/'validation/host_predictions.csv').open(encoding='utf-8-sig',newline='')as h:
        for x in csv.DictReader(h):
            if x['pool']=='main' and x['method']=='Huber' and x['features']=='L3_full':
                pools[x['split']].append(x)
    old={x['path']:x['sha256'] for x in read('reproducibility/baseline/public_manifest.csv')}
    for k in ('platform','manufacturer'):
        f='validation/host_L3_'+k+'.csv'
        assert len(pools[k])==969
        out(f,pools[k])
        assert old[f]==sha(R/f),f
    before=read('reproducibility/baseline/planning_answers.csv')
    after=read('results/planning_answers.csv')
    seq=Counter()
    changes=[]
    def digest(x):
        return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    for a,b in zip(before,after,strict=True):
        assert a['case_id']==b['case_id']
        key=a['case_id'];seq[key]+=1
        delta={k:[a.get(k),b.get(k)] for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)}
        changes.append(dict(case_id=key,branch=seq[key],reference_id=b['reference_id'],fields_checked=len(set(a)|set(b)),changed_fields=len(delta),changes=json.dumps(delta,ensure_ascii=False),before_sha256=digest(a),after_sha256=digest(b)))
    out('validation/planning_revision.csv',changes)
    assert len(seq)==18 and len(changes)==26 and not any(x['changed_fields'] for x in changes),[x for x in changes if x['changed_fields']]
    print('PASS',len(rows),'references',len(seq),'cases',len(changes),'branches, all fields unchanged')
if __name__=='__main__':build()
