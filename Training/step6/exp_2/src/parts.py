"""Create change ledger, equipment branches, provisional registry, model and transfer decisions."""
from lib import *
import core
def parts():
    p={a['key']:a for a in rows('audit/module_points.csv')}
    logic=[('K384','S38',1),('K768','S38',1),('K1536','S15a',1),('K1536','S15b',1),('K1536','S76',2),('K1536','S38',4)]
    dimms={'K384':[(12,32)],'K768':[(24,32),(12,64)],'K1536':[(24,64),(12,128)]}
    states='idle seq_read seq_write random_read random_write'.split()
    branches=[];components=[];choice=[];registry=[]
    def item(h,it,n,st,dom,pu,cover,src,ass,missing,option='common',grade='UNSET'):
        components.append(dict(branch=h,item=it,count=n,status=st,power_domain=dom,per_item_W=pu,
            subtotal_W=pu*n if pu is not None and n is not None else None,coverage=cover,source_id=src,assumption=ass,missing=missing,
            alternative=option,grade=grade,level='部件限定'if grade=='B'else '归属或方案',approved=False))
    for h in dimms:
        item(h,'H100 SXM 80GB',4,'already_counted','NVML board G',None,'含板上 HBM 和已在板内的变换','KP|G4','四张实装，同一作业','上游布线与板外供电另桥接')
        item(h,'EPYC 9554',2,'already_counted',core.PROXY,None,'仅计双顶层代理一次','KP|C5','在运四卡，完整作业规模匹配','不是完整封装或12 V输入，差量另核')
        item(h,'DDR5',None,'unknown','DIMM input',None,h[1:]+' GB 名义分支','KP|XD|M128|D96|MDR','禁止容量直接乘瓦数','读取模块号、条数、负载、电源管理和与Cp重叠')
        item(h,'Board/BMC',1,'unknown','board DC',None,'仅计未入板卡/盘等的基础功能、管理和控制器','XD','无同机负载率，不能套用全机空闲','板级电流、辅助供电、控制器范围')
        item(h,'NIC',2,'unknown','adapter DC',None,'两个200 Gb/s接口，外部交换和机外光电源不计','KC|KP|NIC','不凭接口认定实装型号','板型、线缆光模块、流量与供电路径')
        item(h,'NVMe',None,'unknown','drive DC',None,'14 TB local' if h=='K1536'else '3.4 TB local','KP|XD|SSD','不按标称容量反推盘数','厚度、启动盘、工作状态、背板和阵列卡另核')
        item(h,'NVLink',None,'already_counted','on board',None,'四卡 HGX 直连参考，卡内功耗不重加','KP|HGX','不套八卡交换结构','核板外供电')
        item(h,'PCIe',None,'unknown','external to GPU board',None,'独立供电的交换、重定时器及扩展','HGX|XD','参考拓扑不证明实装','交换芯片是否存在、料号及负载')
        item(h,'Fans',None,'unknown','chassis DC',None,'XD665 示意12个风扇位置','XD|FAN','不把额定或其他风扇乘12计入','DLC或液辅、启用数、转速、温度和占空比')
        item(h,'Pump',None,'unknown','chassis DC',None,'仅按本机取电的泵','XD|DLC','DLC冷却回路不等于机内泵','泵位置、实际输入与归属')
        item(h,'CDU and fabric',None,'outside','rack/facility',None,'机外泵、CDU、共享网络、UPS和变压器','DLC|KP','按电源归属','不在服务器全部进线内')
        item(h,'Bridge',None,'unknown','signed 12 V equivalent',None,'Cp漏项减交叠，加未计VRM、线损及口径校正','BR|FINE','情景显式给 Δ，54 V 仅在假定 G 可直接等效时计算','有符号，待测，不另将损耗计入交流差额')
        item(h,'PSU12/54',None,'unknown','230 VAC',None,'12 V 和54 V 各路转换损耗，分轨均担候选','E1R|D12|D54|H665','1+2 或 2+4 仅为候选，未投支路假定无额外耗电','实装电压、均流、投运数、备用与辅助输入')
        for n,size in dimms[h]:
            choice.append(dict(branch=h,nominal_GB=int(h[1:]),count=n,GB_each=size,
               part={32:'P58356-H21',64:'P58358-H21|P68663-H21',128:'P58360-H21|P68664-H21'}[size],
               ranks={32:'2Rx8',64:'2Rx4',128:'4Rx4 3DS'}[size],C_rule='双路等数，单规格。仅容量算式，非实装或兼容认证',
               min640_met=int(h[1:])>=640,min1024_met=int(h[1:])>=1024,min1028_met=int(h[1:])>=1028,
               source_id='XD|KP',confirmed=False,watts=None))
        for typ in ('typical','max'):
            item(h,'SA210S R4K46A',2,'included','card input proxy',Q(p['NIC'][typ]),'同型号时双卡，非实装确认','NIC|XD|KC',
                 'typical为目录典型，max只作设计上限压力','未给测试线缆、负载及表计域',typ,'B')
        for host,drive,m in logic:
            if h!=host:continue
            for state in states:
                item(h,drive,m,'included','SSD input PS0 RMS',Q(p[drive][state]),p[drive]['device'],'SSD|XD',
                    '一台只选一个盘组和一种工况','HPE OEM固件一致性、实装、RMS向等效有功和盘前损耗均未证',drive+'_'+state,'B')
                for nic in ('typical','max'):
                    # Re-use only part identities. Combination and DC reference plane are separate assumptions.
                    nic_w=Q(p['NIC'][nic])*2;disk=Q(p[drive][state])*m
                    branch='.'.join([h,drive,state,nic]);u0=nic_w+disk
                    branches.append(dict(branch_id=branch,hardware=h,nic='R4K46A',nic_mode=nic,nic_count=2,
                        nic_W=nic_w,storage=drive,drive_sku=p[drive]['sku'],drive_count=m,drive_state=state,
                        drive_W=disk,U0_W=u0,X_W=None,bridge_W=None,grade='C',source_id='NIC|SSD|XD|KC|BR',
                        conditions='两网卡和盘组相容性待证。仅同状态设备输入按12V直流等效试算。其余负荷及桥接另列',
                        bound_only=nic=='max',actual_node=False))
    save('results/components.csv',components);save('results/dimm_options.csv',choice);save('results/bundles.csv',branches)
    return branches

def register(branches):
    reg=[];models=[];errors=[]
    def add(cfg,m,target,g,scope,source,reason,v=None,lo=None,hi=None,pid='',dom=''):
        reg.append(dict(configuration=cfg,model=m,target=target,grade=g,scope=scope,unit='W/node',value=v,
                 low=lo,high=hi,source_id=source,reason=reason,approved=False,parameter_id=pid or cfg+'_'+target,
                 cpu_domain=dom,hardware='Kestrel候选',default=False,output_grade='UNSET' if g=='UNSET'else 'C'))
    for x in rows('results/frozen.csv'):
        cfg=x['configuration'];rest=x['restriction'];n=int(x['G_jobs'])
        domain=x['cpu_domain']
        for target,m,s,d in [('B','M3','没有同机同窗全路 N 与全卡 G','inclusive'),('R','M0','另缺完整封装','package'),
                          ('Rp','M0','另需共同支持的对应代理',domain)]:
            add(cfg,m,target,'UNSET','四卡同一作业在运，'+rest,'NR312|NR302',s,dom=d)
        for m,g,expr,why,evidence in [
            ('M0','UNSET','G+Cp+Rp 或 G+C+R','保留公式，含损耗配套常量未定','results/labels.csv'),
            ('M3','UNSET','G+B','补到同机全路 N 和 G 时先建标，禁止加 C','results/labels.csv'),
            ('M2','C','sum D_j/eta_j','逐只插值，仅在用户显式给定其余项、桥接、支路与供电时输出条件量','results/bundles.csv'),
            ('M1','UNSET','G+Cp+a+bG','无 N、独立重复与负荷支持，不拟合，扣G会引入机械相关','audit/split.csv')]:
            models.append(dict(configuration=cfg,model=m,target='N_AC_inlet',grade=g,scope=rest,
                split='同源组全阻断，按作业、时序、资产、批次、平台核验',n_train=0,n_eval=0,mae_W=None,bias_W=None,
                peak_under_W=None,decision=why,evidence=evidence,formula=expr,common_support=0,n_jobs=n,
                labels=0,valid_target_node_h=0,eligible_jobs=0,unsupported_jobs=n,rejection_pct=100,
                part_mae_W=None,part_bias_W=None,part_sd_W=None,mape_N_pct=None,energy_bias_kWh=None,
                max_under_W=None,missed_windows=None,false_alarms=None,max_job_error=None,unapproved=True))
        for a in branches:
            add(cfg,'M2','U0','C','外给设备路径且仅在运，'+rest,a['source_id'],
                '双网卡最大规格压力，不解释为均值'if a['bound_only']else '只覆盖两网卡和指定盘组，缺X及桥接。非整机上界',
                v=a['U0_W'],pid=cfg+'_'+a['branch_id'],dom=domain)
    for pct in (1,3,5):
        for m in ['M0','M3','M1','M2']:
            allowance=30*pct
            # b=.10 and constant eta=.96 are stress hypotheses only.
            mandatory={'M0':Q(40),'M3':Q(30),'M1':Q(43),'M2':Q(40)/Q('.96')}[m]
            errors.append(dict(configuration='SD-01',model=m,pct=pct,denominator_W=3000,budget_W=allowance,
              abs_G_W=30,abs_Cp_W=None if m=='M3' else 10,propagated_W=mandatory,
              remaining_AC_W=allowance-mandatory,room_feasible=allowance>=mandatory,
              condition={'M0':'30+10','M3':'30，B已含CPU','M1':'假设b=0.1固定，1.1×30+10，另留a、b误差','M2':'假设固定效率0.96，(30+10)/0.96，未计效率和U不确定度'}[m],
              source_id='ASSUME',decision='误差预算敏感性，非参数与上线门槛'))
    save('results/error_budget.csv',errors);save('results/models.csv',models);save('results/registry.csv',reg)
    old=[]
    for r in rows('audit/prior47.csv'):
        k=r['parameter_id'];assert r['approved']=='false'
        if k.startswith('K_'):d='未定';why='全路N未补齐，按CPU匹配域分别保留，九档展开';ref='results/registry.csv'
        elif k.startswith('open_'):
            d='补证未闭合';ref='results/components.csv'
            why={'board_management':'无同机管理支路','independent_fabric':'同系SA210S给部件依据，机内交换未定',
               'fan_pump':'替代风扇实验不等于实装，泵归属未明','DIMM':'候选条数，非对应代际的运行功率不套用',
               'NVMe':'增加7.68及15.36 TB条件，原盘数不外推','supply_loss':'可做逐窗试算，未定实装',
               'CPU_complete':'双顶层代理不是完整封装','corresponding_idle':'未有同机对齐全项空闲'}[k[5:]]
        elif k.startswith('AC_'):d='保留情景';why='同源分路边界试算，范围外继续拒答';ref='results/rails.csv'
        elif k.startswith(('D12','D54')):d='限用';why='原型只在230 V型号、负载支持和额定交集内插';ref='results/rails.csv'
        elif k.startswith('SSD'):d='限用';why='同盘同态参考，最大不当均值';ref='audit/module_points.csv'
        elif k.startswith('table_'):d='仅原表';why='工况差额，机型与测点不迁移';ref='results/table_recheck.csv'
        else:d='排除';why='整机上限异机型'if k=='DGX_MAX'else'ConnectX-7不能替代Slingshot';ref='audit/hardware_prior.csv'
        old.append(dict(prior_id=k,previous_grade=r['grade'],previous_approved=r['approved'],action=d,reason=why,evidence=ref,approved=False))
    assert len(old)==47
    save('results/prior_map.csv',old)
    transfer=[]
    for a,reason,s in [('同机换业务','没有同资产有效期与同状态配对，Kim混部表的实装全卡未闭合','KIM|TRANSFER'),
                 ('同配置异机','两台近似EPYC9554的认证空闲机配盘和PSU不同，非四卡执行','TRANSFER'),
                 ('跨平台','BWQ/BWG双卡、SR670四卡、Latif八卡与目标平台不等价','HD|TRANSFER|S02')]:
        for state in ['bare_idle','resident','ready','active']:
            transfer.append(dict(group=a,scope=state,machine_match='未核对同资产' if a=='同机换业务' else '异机',domain_match='不同或未证',
              n_independent_pairs=0,decision=reason,evidence='audit/sources.csv',source_id=s,fields='共用卡槽、部署、时窗和供电边界',
              base_power='未识别',running_parameter='按业务分开',cooling='不可比或未知',new_pairs=0))
    save('results/transfer.csv',transfer)
if __name__=='__main__':
    p=parts();register(p);print('bundles',len(p),'unapproved')
