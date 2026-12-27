# Unchanged arithmetic, macro, hosts from 4ff520d, src/score.py.
from common import KWH,avg,weighted,math
def arithmetic(errors,seconds,n):
    assert len(errors)>0 and len(errors)==len(seconds) and min(seconds)>0
    v=math.fsum(seconds);absE=math.fsum(abs(i)*s for i,s in zip(errors,seconds))
    net=math.fsum(i*s for i,s in zip(errors,seconds))
    return dict(MAE_W=absE/v,bias_W=net/v,group_net_kWh=n*net/KWH,group_abs_kWh=n*absE/KWH)
def macro(maes,seconds):
    return dict(macro_MAE_W=avg(maes),duration_weighted_W=weighted(maes,seconds))
def hosts(errors,s):
    ae=math.fsum(map(abs,errors));net=math.fsum(errors)
    return dict(host_MAE_W=ae/len(errors),group_error_W=net,group_net_kWh=net*s/KWH,absolute_host_sum_W=ae,
        cancel_fraction=(1-abs(net)/ae if ae>0 else None),host_max_abs_W=max(map(abs,errors)))
