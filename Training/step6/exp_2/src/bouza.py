"""Additional printed Wh example. No time-series labels or inference from tool estimates."""
from lib import *
def supplement(exhibit,splits):
    data=[]
    for r in rows('audit/bouza.csv'):
        f=3600 if r['unit']=='Wh'else 3600000
        t=Q(r['clock_s']);n=Q(r['meter'])*f
        g=Q(r['G_machine']or r['G_unspecified_mode'])*f
        gp=Q(r['G_process'])*f if r['G_process']else None
        cpu=Q(r['CPU_tool'])*f;ct=Q(r['cc_total'])*f
        why='电表覆盖及逐卡身份、采集分辨率和同一运行窗口未证。CodeCarbon是工具报告，非全卡功率记录'
        if t<int(r['meter_s']):why+='。标称时长短于表列电表间隔'
        data.append(dict(setting=r['key'],source_id='BZ',locator='Table '+r['table'],asset=r['asset'],nominal_s=t,
            wattmeter_J=n,tool_gpu_J=g,tool_cpu_J=cpu,tool_total_J=ct,meter_equiv_W=n/t,G_tool_equiv_W=g/t,
            table_gap_W=(n-g)/t,gap_process_mode_W=(n-gp)/t if gp else None,tool_minus_meter_W=(ct-n)/t,
            mode='machine'if gp else 'unspecified',short=t<int(r['meter_s']),physical_B_W=None,reason=why))
        exhibit('BZ',r['key'],r['asset']+' '+r['scope'],'table_cross_tool',why,
            window_s=t,paper_N_W=n/t,paper_G_W=g/t,paper_gap_W=(n-g)/t,
            native_quantity=r['unit'],asset=r['asset'],meter='wattmeter + CodeCarbon',
            interval='电表'+r['meter_s']+'秒，跟踪工具默认15秒，实际刷新待证',
            family='Bouza2023',installed=r['installed'],eligible_for='tool_comparison_only')
    save('results/bouza_diagnostic.csv',data)
    splits.append(dict(run_id='BZ',source_family='Bouza2023',platform='Gemini-1, LaBRI, PC',
        configuration='汇总表按设备分列',strict_block='Bouza2023',n_fit=0,n_eval=0,
        split='计量域、同运行及逐卡记录不可验，全族不进入训练或验证'))
