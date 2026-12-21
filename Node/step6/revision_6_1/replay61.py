"""E1 is restricted to signed historical outputs. No caller-supplied inputs or inference."""
from pathlib import Path
import sys,hashlib,csv,json,math
V=Path(__file__).resolve().parent;R=V.parent
sys.path[:0]=[str(V),str(R/'reproducibility')]
from n02 import projected,rows,digest
import check_metrics
def verify():
    pin=V/'manifest60.csv'
    if digest(pin)!='97f513e05b0a472b990560408894d6b2159ef4fcfa2fa51fe47c006b1d2f8088':raise ValueError('清单版本变化')
    for row in rows(pin):
        if row['path'].startswith('results/')and digest(R/row['path'])!=row['sha256']:raise ValueError('冻结源表摘要不符 '+row['path'])
    if digest(V/'n02.csv')!='39f9e985a806dffdef8825d6a166e1098606da1c3bcc0adb0a8bfd44f0aaccaa':raise ValueError('N02 公开投影摘要不符')
    n02=projected()
    verdict=check_metrics.check(R)
    metrics=rows(R/'results/gpu_metrics.csv')
    missing=[r for r in metrics if int(r['n'])==0]
    assert len(missing)==1344 and all(not r[k]for r in missing for k in ('mae_W','bias_W','mape_pct','rmse_W','p90_abs_W','cut_mae_W'))
    print(json.dumps(dict(verification=verdict,empty_metrics=len(missing),nonempty_metrics=len(metrics)-len(missing),N02_published_projection=len(n02)),ensure_ascii=False),file=sys.stderr)
def grid():
    points=rows(R/'results/profile_grid.csv')
    keys={(i,x)for i in ('P0010','P0123')for x in (.1,.25,.5,.75,.9,1.)}
    assert len(points)==len(keys)
    data=[]
    for x in points:
        d={k:float(x[k]) if x[k] else None for k in ('rho','reference_W','k','G_group_W')}
        keys.remove((x['ref_id'],d['rho']))
        if d['k'] is None:assert d['G_group_W'] is None
        else:assert math.isclose(d['k']*d['reference_W'],d['G_group_W'],rel_tol=1e-10,abs_tol=1e-6)
        data.append(dict(ref_id=x['ref_id'],**d,support_status=x['support_status'],mode='published_replay',fresh_inference=False,formal=False,observed_event=False,independently_validated=False,transfer_validation_status='not_yet_validated'))
    return data
if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=1:raise SystemExit('只允许回放指定 12 个已发布点，不接受新的部署、负荷或参数。禁止 -O。')
    verify()
    for d in grid():print(json.dumps(d,allow_nan=False))
