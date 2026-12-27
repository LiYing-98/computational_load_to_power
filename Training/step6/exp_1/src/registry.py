"""Assemble an explicitly unapproved research inventory, with units, source keys and exclusions."""
from common import *
def run():
    out=[]
    def add(key,target,cfg,state,domain,unit,grade,src,rule,why,lo=None,val=None,hi=None):
        out.append(dict(parameter_id=key,target=target,configuration=cfg,state=state,domain=domain,unit=unit,grade=grade,low=lo,value=val,high=hi,source_ids=src,derivation=rule,limitations=why,approved='false'))
    base='Kestrel_EPYC9554x2_H100x4'
    for kind,domain in [('B','N minus all G'),('R','N minus all G and complete packages'),('R_proxy','N minus all G and RAPL_top0+2_proxy')]:
        for lev in ['SD-01','SD-02','LoRA-02','larger supported jobs']:
            add('K_'+kind+'_'+lev.replace(' ','_'),kind,base,lev,domain,'W/node','unresolved','S01|KRAW|FROZEN','A only after independent measurements','无全部输入，资产与发布时刻待核。B 已含 CPU')
    for k in ['board_management','independent_fabric','fan_pump','DIMM','NVMe','supply_loss','CPU_complete','corresponding_idle']:
        add('open_'+k,k,base,'allocated','unmatched','W/node','unresolved','KP|KC|XD|XOPT|KRAW','逐件实装、供电与状态交叉核实','该配置不能借不同产品标称值补缺')
    for z in rows(O/'results/psu.csv'):
        add('AC_'+z['case'],'R_proxy',base,'SD-01','AC equivalent minus hypothetical DC G and proxy','W/node','scenario' if z['input_W'] else 'unresolved',z['source_ids'],
            'psu.csv '+z['case']+' DC assumptions and linear efficiency interpolation',
            '代用曲线与直流等效，超出测试负载不换算，未确认实装',val=z['R_proxy_trial_W']or None)
    add('DGX_MAX','N_upper','DGX_H100','matched machine only','system input 200-240 VAC','W/node','engineering','DGX','Power Specifications Table 3, 10.2 kW × 1000','厂家最大输入，不是均值或现场保护定值',hi=10200)
    for i,r in enumerate(rows(B/'audit/psu_points.csv')):
        add(r['source_id']+'_'+r['load_pct'],'efficiency',r['source_id'],'measured '+r['out_W']+' W out at 230V 60Hz','input to total DC excluding external test fan','fraction','engineering',r['source_id'],
            r['eff_pct']+' % /100','仅限该样机条件。实机转换须按额定值、分路和温度核准',val=float(r['eff_pct'])/100)
    for k,st,y in [('SSD_i','idle',5),('SSD_r','128K sequential read',10.5),('SSD_w','128K sequential write',12.5),('SSD_w_max','active write maximum RMS',14)]:
        add(k,'storage_DC','Micron 7450 PRO U.3 3840 GB',st,'PS0 RMS','W/device','engineering','SSD','Rev B Table 4，实际相同盘数乘单盘值','状态点，非通用上限，不按容量猜装盘',val=y if k!='SSD_w_max'else None,hi=y if k=='SSD_w_max'else None)
    add('NIC_alt','adapter_DC','MCX75510AAS-HEAT','passive cable','PCIe5 x16 typical','W/device','engineering','CX','19.6 W per matching adapter','不支持向 Slingshot 迁移',val=19.6)
    for t in rows(O/'results/condition_levels.csv'):
        add('table_'+t['host']+'_'+t['state']+'_'+t['target'],t['target']+'_table',t['host'],t['state'],'paper aggregate difference','W/node','scenario',t['source_id']+'|PA','condition_levels.csv 等工况均值与观察极值','报告表值，不具备独立验证。不同卡数仅作对照，不向目标机迁移',t['low_reported_W'],t['mean_W'],t['high_reported_W'])
    ids=[v['parameter_id']for v in out];assert len(set(ids))==len(out)
    for u in out:assert (u['grade']=='unresolved')==all(u[t]is None for t in ('low','value','high'))
    table('results/parameters.csv',out)
    print(collections.Counter(r['grade']for r in out))
if __name__=='__main__':run()
