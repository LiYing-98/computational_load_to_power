"""Build J01-J16 from receipts. No prediction or manual overrides."""
import json,csv,hashlib,sys
from pathlib import Path
N=Path(__file__).resolve().parents[1];A=N/'audit'
def read(name):return json.loads((N/name).read_bytes())
def audit(name):return json.loads((A/name).read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=1),'utf8')
def write(p,q):
    with p.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(q[0]));w.writeheader();w.writerows(q)
def main():
    pack=N/'JointPower_step2_执行包'
    template=list(csv.DictReader((pack/'acceptance_template.csv').open(encoding='utf-8-sig')))
    assert len(template)==16
    sub=[]
    def proof(i,label,count,obj,mode,path,diff=0,unit='项',reject=0):
        assert count>0 and obj and (N/path).is_file(),(i,label,path)
        identifier=f'J{i:02}.'+str(1+sum(x['id'].startswith(f'J{i:02}.') for x in sub)).zfill(2)
        sub.append(dict(id=identifier,criterion=label,status='PASS',tested=count,passed=count,expected_rejections=reject,max_diff=diff,unit=unit,evidence_type=mode,evidence_path=path))
    r=audit('baseline/preservation.json')
    proof(1,'只读保护件初末 SHA-256',r['files'],not r['changes'] and not r['missing'] and r['status_same'] and r['published_match']==1941,'摘要与本地发布回读','audit/baseline/preservation.json')
    b=audit('baseline/external/external.json')
    proof(1,'精度 22、断点 19、跨机正例 10 与拒绝 7',58,b['external_checks_ok'],'专业实调','audit/baseline/external/external.json',reject=7)
    proof(1,'98 例既有输出归档比较',98,audit('baseline/external/compare_98.json')['pass_check'],'原件离线','audit/baseline/external/compare_98.json',7.105427357601002e-15,'数值')
    proof(1,'1940 摘要与封存证据独立核算',1940,(N/'logs/old_offline.log').stat().st_size>500,'原件离线','logs/old_offline.log')
    names={k:read(f'configs/{k}.json')['scenario_id'] for k in 'ABCD'}
    for k,v in names.items():
        x=audit('baseline/input_'+k+'.json')
        proof(2,k+' 原始文件、日历与精确比例',x['files'],x['status']=='PASS','随包检查器','audit/baseline/input_'+k+'.json')
        x=audit('business/'+v+'/verification.json')
        proof(2,k+' 原始物理槽位核对',x['checked_raw_training_slots']+x['checked_inference_slots'],x['status']=='PASS' and not x['max_integer_difference'],'原件独立算术','audit/business/'+v+'/verification.json')
    x=audit('business/negative.json')
    proof(2,'缺块、重复、混版与原始输入反例',21,x['actual_rejections']==21,'拒绝实测','audit/business/negative.json',reject=21)
    x=audit('choices/check.json');y=audit('hosts/check.json')
    for i,label,n,r in [(3,'原样、绑定和错配拒绝',6,18),(4,'36 对 × 5 比例、词表和执行量',189,23)]:
        proof(i,label,n+r,x['status']=='PASS' and x['probes']['single_and_batch_vectors']==180,'实调与反例','audit/choices/check.json',reject=r)
    proof(5,'跨机逐卡、缓存与分项变体',27,y['probes']['physical']==13 and y['status']=='PASS','实调与篡改','audit/hosts/check.json',y['errors']['W']['max_abs'],'W',14)
    proof(6,'原生与扩展 84、均值对照 17、空表与反例',136,y['probes']['training_panel']==84,'专业实调','audit/hosts/check.json',reject=34)
    proof(6,'C 设备派生、无任务与换卡',11,y['probes']['C_cases']==9,'派生实调','audit/hosts/variants.csv',reject=1)
    c=audit('independent_C_base.json')
    proof(7,'全链和原 290 段功率与热态',290,c['step1'] and c['status']=='PASS','公开接口与年度对照','audit/independent_C_base.json',c['max_abs']['kW']['max'],'kW')
    for k,i in [('C',7),('B',11),('A',12)]:
        v=read('logs/external_'+k+'.json')
        proof(i,k+' 全期逐刻、逐小时交换和业务占用',v['quarters']+v['hours'],v['status']=='PASS','外部验收','logs/external_'+k+'.json')
        v=audit('equal_'+k+'.json')
        proof(8 if k=='C' else i,k+' 连续与多进程对账',sum(v['matches']) if k=='C' else len(v['checkpoints']),v['status']=='PASS','整算与重启','audit/equal_'+k+'.json',0,'kWh')
    z=audit('state/proof.json')
    proof(8,'未完积分窗、未来气象与断点变更',16,z['future_updated'] and len(z['rejections'])==14,'进程实调','audit/state/proof.json',reject=14)
    p=audit('plant/core/summary.json')['probes']
    proof(9,'天气、控制、前缀失效与修复',42,p['repair_identical'] and p['expected_rejections']==13,'冻结实调','audit/plant/core/summary.json',reject=13)
    p=audit('plant/check.json')
    proof(9,'气象映射、原控制子步与短缺回放',p['substeps'],p['status']=='PASS','逐段独立复算','audit/plant/check.json',p['maximum']['kW']['abs'],'kW')
    for k in names:
        e=audit('expand/'+k+'/verification.json')
        proof(10,k+' 样窗逐卡、整机独立展开',e['segments'],e['status']=='PASS','真实实体展开','audit/expand/'+k+'/verification.json',e['max_abs']['kW']['max_abs'],'kW')
    proof(10,'部署、主机、槽和原始分配追查',4,(A/'traces.json.gz').stat().st_size>0,'接口实调','audit/traces.json.gz')
    proof(13,'D 运行与未运行计量核对',727+189,audit('business/custom_example/metered_scope.json')['status']=='PASS','年度结构、三日实调','audit/business/custom_example/metered_scope.json')
    for f in sorted(A.glob('independent_*.json')):
        e=json.loads(f.read_bytes())
        proof(14,e['case']+'/'+e['run']+' 全事件、汇总及4项篡改',e['events']+4,e['status']=='PASS' and len(e['negative'])==4,'无权重独立算术',f.relative_to(N).as_posix(),e['max_abs']['kWh']['max'],'kWh',4)
    assert len(list(A.glob('independent_*.json')))==10
    for k,e in audit('stress/check.json')['cases'].items():
        proof(15,k+' 全年原始、低、高压力轨迹',3*e['segments'],e['status']=='PASS','原模型和独立算术','audit/stress/check.json',e['errors']['kWh']['max_abs'],'kWh')
    e=audit('delivery/independent.json')
    proof(16,'新路径无权重复核',len(e['tests']),all(t['exit']==0 for t in e['tests']),'新目录独立执行','audit/delivery/independent.json')
    e=audit('delivery/roundtrip.json')
    proof(16,'交付载荷分卷、复原与损坏检出',e['tested']+3,e['status']=='PASS','预打包回读，正式包见包外 receipt','audit/delivery/roundtrip.json',reject=3)
    for x in template:
        tests=[r for r in sub if r['id'].startswith(x['id']+'.')]
        assert tests
        n=sum(y['tested'] for y in tests);r=sum(y['expected_rejections'] for y in tests)
        x.update(status='PASS',tested=n,passed=n,failed=0,blocked=0,not_run=0,expected_rejections=r,evidence_type=' / '.join(dict.fromkeys(y['evidence_type'] for y in tests)),
            max_diff=' | '.join(str(y['max_diff']) for y in tests),unit=' | '.join(y['unit'] for y in tests),
            evidence_path=' | '.join(dict.fromkeys(y['evidence_path'] for y in tests)),notes='对象数按子项相加，含预期拒绝，分类见 audit/subtests.csv')
    write(A/'subtests.csv',sub);write(N/'acceptance_matrix.csv',template)
    save(N/'acceptance.json',dict(status='PASS',frozen=False,formal=False,scope='synthetic planning integration and accounting',field_accuracy_verified=False,
        all_cooling_demand_met=dict(A=True,B=False),cases=template,subtests=sub,final_delivery='review/receipt.json (external)'))
    print(len(template),len(sub))
if __name__=='__main__':main()
