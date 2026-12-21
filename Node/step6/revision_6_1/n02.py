"""N02 uses only the published AC input column and run identity."""
from pathlib import Path
import sys,math,csv,json,hashlib
V=Path(__file__).resolve().parent;R=V.parent;ROOT=R.parents[1]
sys.path.insert(0,str(R/'src'))
from base6 import rows,write,digest
F='Node/step1/analysis_windows.csv'
FULL='988a50e79970f8125bade48244884d9be3992acfce5ddb96042151bddc865e8d'
PUBLIC='97d6afd898eaad13effcd0d5ac4a514d833aacf8cebcc99c7c648fed9192f45d'
FIELDS='trace_sha256 host_id cpu_sku clock source_locator alignment_method'.split()
def compare(p=None):
    p=p or ROOT/F
    if not p.is_file():raise FileNotFoundError('N02 文件缺失，改用仅回放既有结果的 replay61.py')
    h=digest(p)
    with p.open(encoding='utf-8-sig',newline='')as f:
        rr=csv.DictReader(f);cols=set(rr.fieldnames);required={'source_id','run_id','N_W'}-cols
        if required:raise ValueError('N02 缺必需字段 '+','.join(sorted(required)))
        obs=[x for x in rr if x['source_id']=='N02']
    missing=' '.join(c for c in FIELDS if c not in cols)
    if h not in (FULL,PUBLIC):raise ValueError('N02 版本未核准 '+h+' 缺少 '+missing)
    return reconcile(obs,'full' if h==FULL else 'public',missing,h)
def reconcile(obs,version,missing,h):
    keys={r['run_id']:float(r['N_W']) for r in obs}
    points=[x for x in rows(R/'results/upstream_evidence.csv')if x['local_table']==F and x['metric']=='AC_mean']
    assert len(keys)==len(obs)==len(points)==7 and set(keys)=={x['record_key']for x in points}
    for x in points:assert math.isclose(keys[x['record_key']],float(x['value']),rel_tol=1e-10,abs_tol=1e-6)
    return [dict(source_id='N02',run_id=x['record_key'],N_W=keys[x['record_key']],released_W=x['value'],
       difference_W=keys[x['record_key']]-float(x['value']),version=version,missing_fields=missing,sha256=h,
       physical_alignment_verified=False,formal=False)for x in points]
def projected():
    data=rows(V/'n02.csv')
    assert all(x['source_id']=='N02' and x['sha256']==PUBLIC for x in data)
    return reconcile(data,'sealed_projection',data[0]['missing_fields'],PUBLIC)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('禁止 -O')
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--source',type=Path)
    cli.add_argument('--out',type=Path)
    a=cli.parse_args()
    data=compare(a.source)
    if a.out:write(a.out,data)
    print(json.dumps(dict(version=data[0]['version'],missing=data[0]['missing_fields'],checked=len(data),max_abs_W=max(abs(x['difference_W'])for x in data)),ensure_ascii=False))
