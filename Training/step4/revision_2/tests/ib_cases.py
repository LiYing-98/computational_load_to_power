"""Invoke archived and revised interfaces without importing expected answers at inference."""
import argparse, sys, subprocess, json, hashlib, math, csv, copy, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
V=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,data):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8')
def save(p,L):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f, list(dict.fromkeys(k for row in L for k in row)),lineterminator='\n')
        w.writeheader();w.writerows(L)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def modules(src):
    for n in ('plan_generate','plan_evaluate'):sys.modules.pop(n,None)
    sys.path.insert(0,str(src))
    import plan_generate as gen, plan_evaluate as ev
    sys.path.pop(0)
    assert all(Path(m.__file__).parent==src for m in (gen,ev))
    return gen,ev
def invoke(p,script,*args):
    dest=p/'cli'
    assert not dest.exists() or not any(dest.iterdir()),'fresh output required'
    cmd=[sys.executable,'-B',str(script)]
    rendered=['python','-B',script.name]
    for v in args:
        cmd.append(str(v));rendered.append(v.name if isinstance(v,Path) else str(v))
    cmd+=['--out',str(dest)]
    r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'))
    if r.returncode:
        assert r.returncode==2 and r.stderr.startswith('REJECT '),(r.returncode,r.stderr[-500:])
        assert not dest.exists() or not list(dest.rglob('*'))
    return dict(command=rendered+['--out','cli'],entry_sha256=sha(script),exit=r.returncode,stdout=r.stdout.strip(),stderr=r.stderr.strip(),
                files={x.name:sha(x) for x in sorted(dest.glob('*')) if x.is_file()})
def number(x):return None if x is None or x=='' else float(x)
def score(rows):
    table=[x for x in rows if float(x['origin_s'])==0 and float(x['min_coverage'])==.95 and int(x['scale_s'])==900]
    assert len(table)==1
    x=table[0]
    return dict(status=x['status'],scored=x['status']=='scored',identity=x.get('identity','not_checked'),
                scale_s=int(x['scale_s']),n=int(x['n']),valid_s=float(x['valid_s']),MAE_W=number(x['MAE_W']))
def value(summary,quarter):
    g=next(x for x in summary if x['group_key']=='g')
    unknown=math.fsum(float(x['active_unknown_h']) for x in quarter)
    if g['reason']:return dict(status='unknown',reason=g['reason'],group_W=number(g['group_W']),group_kWh=number(g['group_kWh']),unknown_card_h=unknown)
    return dict(status='known',tier=g['tier'],business=g['business'],registry_id=g['registry_id'],
          group_W=number(g['group_W']),group_kWh=number(g['group_kWh']),unknown_card_h=unknown)
def exercise(name,x,plan,src,repo,o,p,gen,ev,state=None,mutate=None):
    p.mkdir(exist_ok=True,parents=True)
    pred=repo/x['registry'];models=gen.registry(pred)
    dump(p/'plan.json',plan)
    meta=dict(id=name,registry=x['registry'],registry_sha256=sha(pred),seed=x['seed'],
              version='frozen' if src.parent.name=='revision' else 'corrected',
              generator_sha256=sha(src/'plan_generate.py'),evaluator_sha256=sha(src/'plan_evaluate.py'))
    if 'observations' in x:
        groups,events,continuation=gen.generate(plan,models,x['seed'])
        observations=copy.deepcopy(x['observations'])
        if mutate:mutate(events,observations)
        save(p/'events.csv',events);save(p/'observations.csv',observations)
        meta.update(group=x['key'],clock=x['clock'],origin=x['origin'],coverage=x['coverage'])
        try:
            w,s=ev.evaluate(events,observations,x['key'],x['origin'],x['coverage'],x['clock'])
        except ValueError as err:
            actual=dict(status='reject',scored=False,reason=str(err))
        else:
            dump(p/'function.json',dict(scores=s,windows=w));actual=score(s)
        cli=invoke(p,src/'plan_evaluate.py','--intervals',p/'events.csv','--observed',p/'observations.csv','--group',x['key'],'--clock',x['clock'])
        output=score(gen.read(p/'cli/scores.csv')) if not cli['exit'] else None
    else:
        args=['--plan',p/'plan.json','--registry',pred,'--seed',str(x['seed'])]
        if state:
            dump(p/'state_in.json',state);args.extend(['--resume',p/'state_in.json'])
        try:groups,events,continuation=gen.generate(plan,models,x['seed'],state)
        except ValueError as err:
            actual=dict(status='reject',emitted=False,reason=str(err))
        else:
            qt=list(gen.rows_of_curve(gen.aggregate(events,plan['installed']),900,dict(plan,seed=x['seed'])))
            dump(p/'function.json',dict(groups=groups,events=events,state=continuation,quarters=qt))
            actual=value(groups,qt)
        cli=invoke(p,src/'plan_generate.py',*args)
        output=value(gen.read(p/'cli/groups.csv'),gen.read(p/'cli/pool_900.csv')) if not cli['exit'] else None
    assert plan==read(p/'plan.json')
    if actual['status']=='reject':
        assert cli['exit']==2 and cli['stderr']=='REJECT '+actual['reason'] and not cli['files'],(name,actual,cli)
        assert not (p/'function.json').exists()
        output=actual.copy()
    assert actual==output,(name,actual,output)
    dump(p/'receipt.json',dict(**meta,function=actual,cli=cli,cli_extracted=output))
    return actual
def run_batch(repo,o,version):
    src=repo/'Training/step4/revision/src' if version=='frozen' else V/'src'
    gen,ev=modules(src)
    allcases=read(o/'audit/inputs.json')
    cases=[(k,x) for k,x in allcases.items() if k.startswith(('I','B'))]
    assert len(cases)==36
    def run(pair):
        k,x=pair;plan=read(repo/x['catalog']/x['plan'])
        if 'set' in x:
            group=plan['groups'][0];group.update(x['set'])
            for key in x['drop']:group.pop(key)
        p=o/'results/ib'/version/k
        return k,exercise(k,x,plan,src,repo,o,p,gen,ev)
    with ThreadPoolExecutor(max_workers=4) as pool:actual=dict(pool.map(run,cases))
    dump(o/'audit'/('ib_actual.json' if version=='corrected' else 'ib_frozen.json'),actual)
    print(version,len(actual),{t:sum(z['status']==t for z in actual.values()) for t in ['scored','known','unknown','reject']},flush=True)
def summarize(repo,o):
    # Read answer fields only after both versions have returned.
    spec=read(repo.parent/'.runtime/Training_step4_revision_2_kit_ceb81968/examples/identity.json')
    expected={x['id']:x['expect'] for t in ['evaluation','generation'] for x in spec[t]['cases']}
    table=[]
    for version,file in [('frozen','ib_frozen.json'),('corrected','ib_actual.json')]:
        for name,z in read(o/'audit'/file).items():
            code,_,clock=name.partition('_')
            path=o/'results/ib'/version/name
            rc=read(path/'receipt.json')
            assert z==rc['function']==rc['cli_extracted']
            assert all(sha(path/'cli'/n)==h for n,h in rc['cli']['files'].items())
            if version=='frozen':
                # Reproduction of old outcomes, not approval of their semantics.
                if code.startswith('I'):assert z['status']=='scored' and z['n']==4 and z['valid_s']==3600.
                if code in ('B03','B04'):assert z['business']=='' and z['status']=='known'
                if code=='B05':assert z['status']=='unknown'
                goal='scored' if code.startswith('I') else ('unknown' if code in ('B05','B06','B08') else 'known')
            else:
                goal=expected[code]
                if z['status']=='reject':
                    assert 'reason=' in z['reason'] and rc['cli']['exit']==2 and not rc['cli']['files']
                    if code.startswith('I'):
                        assert 'group=g side=observation' in z['reason']
                        assert ('row=2' if code=='I14' else 'row=1') in z['reason']
                    else:assert z['reason'].endswith('business_conflict')
            actual=z.get('identity') if z['status']=='scored' and version=='corrected' else z['status']
            assert goal==actual
            table.append(dict(family=name[0],case_id=code,clock=clock,version=version,expected=goal,actual=actual,reason=z.get('reason',''),
              identity_state=z.get('identity',''),n=z.get('n'),valid_s=z.get('valid_s'),mae_W=z.get('MAE_W'),group_W=z.get('group_W'),
              group_kWh=z.get('group_kWh'),unknown_card_h=z.get('unknown_card_h'),evidence=(path/'receipt.json').relative_to(o).as_posix(),
              verdict='PASS' if version=='corrected' else 'REPRODUCED'))
    assert len(table)==72
    save(o/'audit/ib_cases.csv',table)

def command():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--part',choices=['frozen','corrected','all'],default='all')
    a=p.parse_args();r=a.repo.resolve();o=a.out.resolve()
    if a.part!='corrected':run_batch(r,o,'frozen')
    if a.part!='frozen':
        run_batch(r,o,'corrected')
        from ib_more import extras
        extras(r,o)
        summarize(r,o)
if __name__=='__main__':command()
