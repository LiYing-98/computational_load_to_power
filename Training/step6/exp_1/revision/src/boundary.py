"""R01. Trace each inherited device and value without manufacturing labels."""
from base import *
def main():
    info={
    'IN':('机箱全进线有功电能表','J / Wh / kWh，同窗差分','已证实交流时含一次，当前未知','同资产的全部端口与相同有效掩码，排除 UPS 侧及未拆分共享电源架','N'),
    'G':('各卡板级传感器','板端平均 W','未含服务器 PSU，板载转换按覆盖归入 G','全卡累计。板载显存与链路已含部分不再相加','G'),
    'GX':('额外卡或未工作槽','按实装槽位的 W','不另加 PSU','驻留、待机和他作业卡均须核实，未知不作零','G'),
    'CPU':('每颗独立封装','J / 有效秒','未含服务器 PSU','对封装子域去重，禁与 B 或 CPU 代理并加','C'),
    'CP':('顶层 0 和 2','计数器差分 J / 有效秒','未含服务器 PSU','仅 RAPL 代理，互斥于 C，域差留在 R_proxy','C_proxy'),
    'PS':('每只 PSU 交流输入及直流输出','同窗输入 W 减输出 W','已在 N、B、R、R_proxy 内','仅完整直流法加入一次，不能再除效率或扣第二次','L'),
    'EXT':('机架外、外供冷源及上游','边界外独立计量','不进本机','外置 UPS、集中冷却、外部网络及配电另列','outside')}
    result=[]
    for r in get('boundary.csv'):
        k=r['id'];tag='G'if k in ('G0','G1','G2','G3')else k
        port,unit,loss,rule,a=info.get(tag,(r['port'],'供电端直流 W，需去重','U 不含服务器 PSU','仅实装且未被其他传感器包含时纳入 U','U'))
        if k=='THERM':rule='只纳入机内供电，外供泵单计，风扇试验耗电不直接移入'
        result.append(dict(r,measure_at=port,quantity=unit,psu_loss=loss,rule=rule,target=a,
             source='exp/results/boundary.csv#'+k,verified_ac_W=None,verified_other_dc_W=None,
             evidence='历史分项'if tag in ['G','CP']else '外部'if tag=='EXT'else '边界定义，待实装与计量证据'))
    assert len(result)==16
    write('results/boundary.csv',result)
    plan=read(E/'plans/responses/SD.json')
    parts=plan['original']['ledger'][0]['parts_W'];g,c=map(lambda k:D(str(parts[k])),('G','C_proxy'))
    ref=countmap(get('psu.csv'),'case')['min_10'];u,l=map(D,[ref['other_dc_W'],ref['conversion_loss_W']])
    assert (g,c)==(D(ref['G_dc_W']),D(ref['C_proxy_dc_W']))
    assert plan['full_kW'] is None and close(g+c,D(str(plan['known_kW']))*1000,'1e-11')
    assert u+l==D(ref['R_proxy_trial_W']) and g+c+u+l==D(ref['input_W'])
    n=D(2470+240+290)/D('.96')
    assert n==3125 and n-2470==655 and n-2470-240==415 and n-2470-230==425
    def out(key,g,c,dom,u,l,n,loss,origin,note):
        return dict(route=key,scope='单机 W',G_W=g,C_domain=dom,C_or_proxy_W=c,other_equivalent_dc_W=u,
                    DC_W=None if u is None else g+c+u,loss_W=l,known_parts_W=g+c,
                    PSU_in_total=loss,N_or_scenario_W=n,B_W=None if n is None else n-g,
                    R_W=n-g-c if dom=='package' else None,R_proxy_W=n-g-c if dom!='package'and n is not None else None,
                    actual_ac_W=None,approved=False,source=origin,limit=note)
    write('results/reconciliation.csv',[
       out('synthetic',2470,240,'package',290,125,n,True,'合成 η=0.96','N=3000/0.96，R=U+损耗'),
       out('same_N_proxy',2470,230,'proxy',300,125,n,True,'合成，固定同一 N','U_proxy=290+(240-230) 是等效差额，真实设备清单不变'),
       out('SD',g,c,'RAPL_top0+2_proxy',None,None,None,False,'exp/plans/responses/SD.json','仅分项，未取得全路交流输入'),
       out('min_10',g,c,'RAPL_top0+2_proxy',u,l,g+c+u+l,True,'exp/results/psu.csv#min_10','假设分项直流等效，条件试算。不可作为新增默认值')])
    rules=[
       ('N','ac_inlet','全进线有功电量 / 同窗秒','是','同机独占、全路、同状态、时钟、表计及无复位','合格输入，现缺'),
       ('B','ac_inlet','N − G','是','全卡同时覆盖，B 已含 CPU','不可再加 C'),
       ('R','ac_inlet','N − G − C','是','仅完整封装域','不能搭配代理'),
       ('R_proxy','ac_inlet','N − G − C_proxy','是','代理匹配，包含 C − C_proxy','不能解释为设备净值'),
       ('K','component','G + C_proxy','否','明确槽位，分项按台计一次','非全机或直流实测总和'),
       ('DC','dc_output','G + C + U','否','各项直流等效、无缺漏、无重叠','U 不含电源损耗'),
       ('scenario','AC估算','Σ D_j / η_j','是，情景','分担与效率适用，禁止二次换算','仅情景，非全机标签'),
       ('unknown','BMC / IPMI','缺测点或量型','未知','核实实际传感器及端口','拒绝交流差额'),
       ('shared','架级','共享电源未拆分','未知','只保留共享边界','不得均摊'),
       ('apparent','VA','视在功率','不适用','不替代有功电量','拒绝')]
    write('results/domain.csv',[dict(zip('output point expression PSU prerequisite usage'.split(),x))for x in rules])
    print('R01: 16 inherited devices; 4 reconciliations; loss + U =',l+u)
if __name__=='__main__':main()
