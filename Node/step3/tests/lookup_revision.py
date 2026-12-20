"""Check strict numeric filters and rack accounting against recorded pre-revision answers.

Run python -B -X utf8 tests/lookup_revision.py. No write to the parameter library.
--capture-base accepts an original stage folder. If the original answers already
exist it verifies them in memory and never overwrites them.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
BASE='3f402d2234c57507cd2950ad13029f95e24f3d85'
PRE='a7b09bfe57a5e1d8cd9297918638dbad8fdcdd5faaca7f3df48854742b7b1998'
ORIGINAL_DATA='d2e6f152a821b5960262c20aca2d8e96549e31d6db87626afd5357e4fba4fa80'
BEFORE=ROOT/'validation/lookup_revision_before.json'
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def compact(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def readfile(n):
    with (ROOT/n).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def writefile(n,data):
    (ROOT/n).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')

Q=dict(target='N_b',state='reported_idle',boundary='AC_input')
F=dict(Q,reference_id='F11')
H=dict(Q,reference_id='HW06')
R=dict(Q,unit='rack',model='Atlas 900 A3 SuperPoD')
# No card wattages or calculated node-level equivalents belong to these cabinet scenarios.
CASES=[]
def add(name,q,expected,replace=None):
    CASES.append((name,q,expected,replace or {}))

add('F11_200.0',dict(F,psu_W=200.0),'missing')
add('F11_2000',dict(F,psu_W=2000),'F11')
add('F11_2000.0',dict(F,psu_W=2000.0),'F11')
add('F11_comma',dict(F,psu_W='2,000'),'F11')
add('F11_comma_decimal',dict(F,psu_W='2,000.0'),'F11')
add('F11_almost',dict(F,psu_W='2000.00000000000001'),'missing')
add('F11_bad_grouping',dict(F,psu_W='2,00.0'),'Invalid')
add('F11_wrong_unit',dict(F,psu_W='2000 GB'),'Invalid')
add('F11_wrong_scale',dict(F,psu_W='2 kW'),'Invalid')
add('F11_missing_value',dict(F,psu_W=2000),'missing',{'psu_W':''})
add('F11_unknown_value',dict(F,psu_W=2000),'missing',{'psu_W':'unknown'})
add('F11_missing_count',dict(F,ssd=0),'missing',{'ssd':''})
add('F11_known_zero',dict(F,ssd=0),'F11',{'ssd':0})
add('F11_count_equivalent',dict(F,ssd=2),'F11',{'ssd':'2.00'})
add('F11_count_collision',dict(F,ssd=20),'missing',{'ssd':'2.0'})
add('F11_subinteger',dict(F,ssd='2.00000000000000001'),'Invalid')
add('HW06_153.6',dict(H,dram_GB=153.6),'missing')
add('HW06_1536',dict(H,dram_GB=1536),'HW06')
add('HW06_1536.0',dict(H,dram_GB='1,536.0'),'HW06')
add('HW06_DRAM_unit',dict(H,dram_GB='1536 W'),'Invalid')
add('HW06_DRAM_unknown',dict(H,dram_GB=1536),'missing',{'dram_GB':'未知'})
add('HW06_DRAM_blank',dict(H,dram_GB='1,536'),'missing',{'dram_GB':''})
add('HW06_other_filter',dict(H,dram_GB='1536.00',psu_W=260.0),'missing')
add('rack_all',R,'HW15 HW16')
add('rack_8',dict(R,node_count=8,npu_per_node=8),'HW15')
add('rack_4',dict(R,node_count=4,npu_per_node=8),'HW16')
add('rack_4_only',dict(R,node_count=4),'HW16')
add('rack_npu_only',dict(R,npu_per_node=8),'HW15 HW16')
add('rack_wrong_NPU',dict(R,npu_per_node=4),'missing')
add('rack_absent',dict(R,node_count=6),'missing')
add('rack_wrong_reference',dict(R,reference_id='HW15',node_count=4),'missing')
add('rack_wrong_port',dict(R,boundary='DC_input',node_count=4),'missing')
add('rack_wrong_state',dict(R,state='S1',node_count=4),'missing')
add('rack_unknown_count',dict(R,node_count=4),'missing',{'node_count':''})
add('rack_unknown_npu',dict(R,npu_per_node=8),'missing',{'npu_per_node':'未知'})
add('rack_two_branches',dict(R,units_on=2),'HW15 HW16')
add('rack_two_HW15',dict(R,node_count=8,npu_per_node=8,units_on=2),'HW15')
add('rack_three_HW16',dict(R,node_count='4.0',npu_per_node='8.00',units_on=3),'HW16')
add('rack_zero_on',dict(R,node_count=4,npu_per_node=8,units_on=0),'HW16')
add('rack_wrong_unit',dict(R,unit='node',node_count=8),'Invalid')
add('rack_disallow_zero_node',dict(R,node_count=0),'Invalid')
add('rack_disallow_bool',dict(R,npu_per_node=True),'Invalid')
add('rack_disallow_fraction',dict(R,node_count=4.2),'Invalid')
add('rack_disallow_negative',dict(R,npu_per_node=-8),'Invalid')
add('rack_disallow_cards',dict(R,node_count=4,cards_per_node=8),'Invalid')
add('rack_disallow_total',dict(R,node_count=4,total_cards=32,units_on=1),'Invalid')
add('rack_disallow_add',dict(R,node_count=4,nodes_on=4,units_on=1),'Invalid')
add('rack_no_B',dict(R,target='B_b',node_count=4),'missing')
add('rack_no_N0',dict(R,target='N0',state='S0',node_count=4),'missing')

def run(api,db,q,patch):
    work=[dict(x,**patch)for x in db] if patch else db
    try:
        ans=api.query(q,work)
    except Exception as exc:
        return {'exception':type(exc).__name__,'reason':str(exc)}
    fields='reference_id value_kind mid_W grade power_unit unit resolved_config count_basis node_count npu_per_node units_on subtotal_kW subtotal_type source_id evidence_type can_use_N0 can_connect_gpu missing'.split()
    return [{k:r.get(k,'')for k in fields}for r in ans]
def verdict(actual,q,expect):
    if isinstance(actual,dict):
        return actual.get('exception')=='Invalid' and expect=='Invalid'
    if expect=='Invalid':return False
    if expect=='missing':
        return len(actual)==1 and actual[0]['value_kind']=='missing' and bool(actual[0]['missing']) and all(actual[0][k]==''for k in ('mid_W','reference_id','subtotal_kW'))
    if sorted(x['reference_id']for x in actual)!=expect.split():return False
    for z in actual:
        k=z['reference_id']
        if z['value_kind']!='point':return False
        if k in ('F11','HW06'):
            if float(z['mid_W'])!={'F11':440.,'HW06':1431.91}[k]:return False
            continue
        nodes,w={'HW15':(8,34748.27),'HW16':(4,18171.62)}[k]
        if str(z['node_count'])!=str(nodes) or str(z['npu_per_node'])!='8':return False
        if f'{nodes} 个计算节点'not in z['resolved_config'] or '每节点 8 个加速器'not in z['resolved_config']:return False
        if '计算柜'not in z['count_basis'] or '互斥'not in z['subtotal_type']:return False
        if z['unit']!='rack'or z['power_unit']!='W/rack'or float(z['mid_W'])!=w:return False
        if z['source_id']!='Huawei_FTPA'or z['evidence_type']!='厂商估算'or z['grade']!='B':return False
        if z['can_use_N0']or z['can_connect_gpu']:return False
        if 'units_on'in q:
            if z['subtotal_kW']!=round(w*q['units_on']/1000,7):return False
        elif z['subtotal_kW']!='':return False
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture-base',type=Path)
    args=p.parse_args()
    source=(args.capture_base or ROOT).resolve()
    if args.capture_base:
        if digest(source/'lookup.py')!=PRE or digest(source/'evidence/observations.csv')!=ORIGINAL_DATA:
            raise ValueError('Require original lookup and observations')
    sys.path.insert(0,str(source))
    import lookup
    db=lookup.database()
    calls={k:dict(request=q,replace_in_memory=patch,expected=expected,actual=run(lookup,db,q,patch))for k,q,expected,patch in CASES}
    for r in calls.values():r['pass']=verdict(r['actual'],r['request'],r['expected'])
    if args.capture_base:
        snapshot=dict(commit=BASE,lookup_sha256=PRE,observations_sha256=ORIGINAL_DATA,cases=calls)
        if BEFORE.exists():
            if snapshot!=json.loads(BEFORE.read_text(encoding='utf8')):raise ValueError('Original replay differs')
            print('Reproduced',len(calls),'original cases without replacing the record')
        else:
            writefile(BEFORE,snapshot)
            print('Recorded baseline',len(calls),'cases;',sum(not x['pass'] for x in calls.values()),'regressions')
        return
    prev=json.loads(BEFORE.read_text(encoding='utf8'))
    if (prev['lookup_sha256']!=PRE or prev['observations_sha256']!=ORIGINAL_DATA or prev['commit']!=BASE
        or set(prev['cases'])!=set(calls)):raise ValueError('baseline mismatch')
    checks=[]
    for k,rec in calls.items():
        old=prev['cases'][k]
        if old['pass']!=verdict(old['actual'],old['request'],old['expected']):raise ValueError('baseline verdict '+k)
        for key in ('request','replace_in_memory','expected'):
            if old[key]!=rec[key]:raise ValueError('different test '+k)
        checks.append(dict(case_id=k,request=compact(rec['request']),in_memory_override=compact(rec['replace_in_memory']),
            expected=rec['expected'],before=compact(old['actual']),actual=compact(rec['actual']),
            before_pass=old['pass'],passed=rec['pass'],tolerance=0))
    cmd=[sys.executable,'-B','-X','utf8','lookup.py','--input','examples/rack_cases.csv']
    ans=json.loads(subprocess.check_output(cmd,cwd=ROOT))
    exact={'R01':[('HW15',8,8,34748.27,34.74827),('HW16',4,8,18171.62,18.17162)],
           'R02':[('HW15',8,8,34748.27,69.49654)],'R03':[('HW16',4,8,18171.62,36.34324)],'R04':[('',None,None,None,None)]}
    actual={}
    for z in ans:
        actual.setdefault(z['case_id'],[]).append((z['reference_id'],int(z['node_count'])if z['reference_id']else None,
            int(z['npu_per_node'])if z['reference_id']else None,float(z['mid_W'])if z['mid_W']else None,z['subtotal_kW']if z['reference_id']else None))
    checks.append(dict(case_id='rack_CLI',request='examples/rack_cases.csv',expected=compact(exact),actual=compact(actual),
                       passed=exact==actual,tolerance=0))
    if exact==actual:lookup.out('results/rack_answers.csv',ans)
    lookup.out('validation/lookup_revision.csv',checks)
    errors=[x['case_id']for x in checks if not x['passed']]
    summary=dict(status='FAIL'if errors else'PASS',before_sha256=digest(BEFORE),paired=len(calls),
        original_failures=sum(not x['pass']for x in prev['cases'].values()),tests=len(checks),passed=len(checks)-len(errors),
        failed=errors,rack_CLI_branches=len(ans),tolerance=0)
    writefile('validation/lookup_revision.json',summary)
    print(compact(summary))
    if errors:raise SystemExit(1)

if __name__=='__main__':main()
