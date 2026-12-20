"""Optional SERT rack comparison. Never returns an installed-system baseline or a GPU component."""
from host_model import *
import argparse
def unavailable(reason):
    return dict(scope='SERT rack comparison only',grade='D',mid_W=None,reason=reason,can_use_N0=False,can_derive_B=False)
def query(arg):
    if arg.get('target')!='H' or arg.get('state')!='sert_idle' or arg.get('boundary')!='SERT_system_input':
        return unavailable('仅限 H、sert_idle、SERT_system_input。')
    if arg.get('unit')!='node' or arg.get('form')!='Rack-mount' or str(arg.get('installed_accelerators'))!='0':
        return unavailable('需明确单台机架、无实装加速器。')
    if any(k not in {'target','state','boundary','unit','form','installed_accelerators','reference_id','processor','n_cpu','cores','n_dimm','memory_GB','n_hdd','n_ssd','vendor','n_psu','psu_rating_W','psu_redundant','liquid_delivery','allow_scenario'} for k in arg):
        return unavailable('字段不受支持。请勿输入目标实测值或额外边界。')
    if 'MI300' in str(arg).upper():return unavailable('集成平台不适用。')
    controls=read('parameters/host_control.csv')
    if arg.get('reference_id'):
        for r in controls:
            if r['reference_id']==arg['reference_id']:
                for k in arg:
                    if k in ('processor','n_cpu','cores','n_dimm','memory_GB','n_hdd','n_ssd','vendor','n_psu','psu_rating_W','psu_redundant','liquid_delivery') and str(arg[k])!=str(r[k]):
                        return unavailable('给定字段与原始记录不一致。')
                return dict(method='M0',reference_id=r['reference_id'],source_id='H_EPA',scope='仅此 SERT 配置',grade=r['grade'],mid_W=float(r['point_W']),H_by_rule=r['H_by_rule'],can_use_N0=False,can_derive_B=False,restriction=r['use'])
        return unavailable('未找到对应的单机对照记录。')
    if arg.get('allow_scenario') is not True:return unavailable('需显式启用 allow_scenario 才能外推。')
    try:
        n=int(arg['n_cpu']);d=int(arg['n_dimm'])
        assert all(type(arg[k])is int for k in ('n_cpu','n_dimm')) and n>0 and d>0
        for k in ('n_psu','cores','n_ssd','n_hdd'):
            if k in arg:assert type(arg[k])is int and arg[k]>=(0 if k in ('n_ssd','n_hdd')else 1)
        for k in ('psu_rating_W','memory_GB'):
            if k in arg:assert type(arg[k]) in (int,float) and math.isfinite(arg[k])and arg[k]>0
    except (KeyError,AssertionError,TypeError,ValueError):return unavailable('须提供实装 CPU 颗数、DIMM 条数，数量应为非负整数，装机量和额定值应为正。')
    if not arg.get('processor'):return unavailable('须提供 CPU 型号。')
    mapper=[r for r in controls if compact(r['processor'])==compact(arg['processor'])]
    if not mapper or mapper[0]['cpu_series']=='UNK':return unavailable('处理器无法匹配，需核型号。')
    item={k:arg.get(k,'') for k in ALL}
    item.update(cpu_series=mapper[0]['cpu_series'],psu_used_W=arg.get('psu_rating_W',''),memory_used_GB=arg.get('memory_GB',''))
    lv='L3_full' if any(k in arg for k in ('vendor','n_psu','psu_rating_W','psu_redundant','liquid_delivery'))else'L2_disks'
    fields=SETS[lv]
    if not available(item,fields):return unavailable('条件试算还需字段：'+' '.join(k for k in fields if not observed(item,k)))
    if any(float(x['cores'])!=float(item['cores']) for x in mapper):return unavailable('核心数量与原记录不一致或有歧义。')
    if not any(all(str(x[k])==str(item[k])for k in ('n_cpu','cpu_series')) for x in controls):return unavailable('未见该 CPU 系列和路数的组合。')
    if 'vendor'in fields and all(x['vendor']!=item['vendor']for x in controls):return unavailable('厂商未知。')
    for x in controls:x['point_W']=float(x['point_W'])
    pred,flag=regress(controls,[item],fields,['Huber'])
    if flag[0]:return unavailable('超出已记录的主机字段支持：'+flag[0])
    y=float(pred['Huber'][0])
    if y<=0:return unavailable('非正估计被拒绝。')
    lo,hi=calibration(controls,lv)['Huber']
    return dict(scope='仅供同制度机架 SERT 主机比较；无逐机拆卡证明',source_id='H_EPA',level=lv,grade='C',method='Huber',n_train=len(controls),mid_W=round(y,2),low_W=round(y+lo,2)if y+lo>0 else None,high_W=round(y+hi,2),range_type='训练组交叉验证经验残差 Q05–Q95；非正下界不返回。非置信区间。',can_use_N0=False,can_derive_B=False,validation='开发性工程试算。全表拟合，不构成独立验证，不与卡功率相加。')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json',required=True)
    args=parser.parse_args()
    print(json.dumps(query(json.loads(args.json)),indent=2,ensure_ascii=False))
