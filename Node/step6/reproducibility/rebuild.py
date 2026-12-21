"""Clean staged replay. Rebuilds into an isolated directory, then compares the released files."""
import sys,os,tempfile,shutil,json,time
from pathlib import Path
D=Path(__file__).resolve().parent
R=D.parent;X=R/'.runtime'
sys.dont_write_bytecode=True
sys.path[:0]=[str(D),str(R/'src')]
os.environ['MPLCONFIGDIR']=str(X/'mpl')
import review,check_metrics
def build(out,skip_raw=False):
    import gpu6,non6,physical6,handoff6,call6,plan6,evidence6,fig6,catalog6
    for folder in ['audit','results','figures','examples']:(out/folder).mkdir(parents=True,exist_ok=True)
    shutil.copyfile(R/'audit/engine_sources.csv',out/'audit/engine_sources.csv')
    mods=[gpu6,non6,physical6,handoff6,call6,plan6,evidence6,fig6]
    if not skip_raw:
        import raw6
        mods.append(raw6)
    mods.append(catalog6)
    for mod in mods:
        begin=time.monotonic()
        mod.build(out)
        print(mod.__name__,round(time.monotonic()-begin,2),'s',flush=True)
    if not skip_raw:assert (out/'audit/raw_occupancy.csv').exists(),'缺原始档，另用 --skip-raw 做限定复算'
    print(json.dumps(dict(independent=review.independent(out),parents=check_metrics.check_upstream(out)),ensure_ascii=False))
def preflight(skip):
    """Inspect actual inputs first. A limited replay is never counted as an E3 build."""
    import csv,importlib.util
    root=R.parents[1]
    sys.path.insert(0,str(R/'revision_6_1'))
    sys.path.append(str(root/'step5/.packages'))
    import n02
    issues=[]
    for entry in review.rows(R/'audit/sources.csv'):
        k=entry['path']
        if skip and '/.runtime/' in k:continue
        p=root/k
        if not p.is_file():issues.append(('missing',k))
        elif review.sha(p)!=entry['sha256']:issues.append(('different',k))
    for module in ('numpy','pandas','matplotlib','sklearn','pyarrow','joblib','catboost','xgboost','threadpoolctl'):
        if importlib.util.find_spec(module) is None:issues.append(('dependency',module))
    try:
        z=n02.compare()
        print('N02',z[0]['version'],len(z),'AC_mean checked. Missing fields:',z[0]['missing_fields'] or 'none')
    except (ValueError,FileNotFoundError,AssertionError) as e:
        issues.append(('N02',str(e)))
    if issues:
        for reason,path in issues:print(reason,path,file=sys.stderr)
        print('E3 未执行。请恢复以上同版本输入或依赖。--skip-raw 只略过原始遥测。',file=sys.stderr)
        print('公开结果可运行 python -I -B -S -X utf8 Node/step6/revision_6_1/replay61.py',file=sys.stderr)
        print('有已核验特征、冻结预测与 B3 时可用 method=frozen，命令见 revision_6_1/report.md。',file=sys.stderr)
        raise SystemExit(2)

def clean():
    if not __debug__:raise RuntimeError('do not use -O')
    import argparse
    cli=argparse.ArgumentParser();cli.add_argument('--skip-raw',action='store_true');skip=cli.parse_args().skip_raw
    preflight(skip)
    X.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=X,prefix='clean_')as td:
        out=Path(td)
        build(out,skip)
        items=sorted(p.relative_to(out)for p in out.rglob('*') if p.is_file())
        if skip:
            print('LIMITED: 未复算原始遥测及并入原始档的总源表')
            items=[p for p in items if p.as_posix()!='audit/sources.csv']
        changed=[p.as_posix()for p in items if not (R/p).is_file()or review.sha(out/p)!=review.sha(R/p)]
        print('reconstructed',len(items),'different',changed)
        assert not changed,'版本、输入、环境或输出差异，请分别检查，不覆盖本地结果'
if __name__=='__main__':clean()
