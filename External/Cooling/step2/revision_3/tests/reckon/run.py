"""Fresh independent replay and mutation checks. Run from revision_3.

python -B -X utf8 tests/reckon/run.py runs/reckon --candidate runs/first
"""
import argparse
import ast
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from cases import cases

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
SRC=ROOT/'src'


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def save(path,value):
    with path.open('x',encoding='utf8') as f:
        json.dump(value,f,ensure_ascii=False,allow_nan=False,indent=2)


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def fingerprint():
    return {p.relative_to(ROOT).as_posix():hash_file(p)
            for root in (SRC,ROOT/'configs') for p in sorted(root.rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts}


def invoke(dest,tag,script,*args,expected=0):
    p=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(HERE/script),*map(str,args)],
                     cwd=ROOT,capture_output=True,text=True,encoding='utf8')
    # Temporary copies receive distinct random names. Log their roles and hashes.
    def relative(path):
        rel=path.relative_to(ROOT).as_posix()
        return 'temporary/src' if path.name=='src' and path!=SRC else rel
    record=dict(script='tests/reckon/'+script,flags=['-I','-B','-X','utf8'],
                args=[relative(v) for v in args],expected_exit=expected,exit=p.returncode,
                stdout=p.stdout,stderr=p.stderr.replace(str(ROOT),'.'))
    save(dest/(tag+'.json'),record)
    require(p.returncode==expected,(tag,record))


def contrast(fixtures,outputs):
    data=outputs['cases']
    pairs={}
    for strategy in ('fixed','capacity'):
        for source in ('DX','FC'):
            group=f'{strategy}_{source}'
            labels=[group+'_15',group+'_10']
            inputs=[deepcopy(fixtures[name]) for name in labels]
            for i,fixture in enumerate(inputs):
                del fixture['name']
                floor=fixture['config']['dx'].pop('cop_min_outdoor_C')
                require(floor==(15,10)[i],'floor changed')
            require(inputs[0]==inputs[1],'one-variable contrast invalid')
            first,second=[data[name] for name in labels]
            require(first['uid']!=second['uid'],'config fingerprint unchanged')
            require(first['eta']==second['eta'],'rating changed')
            x,y=first['steps'],second['steps']
            cols='mode T_out_C T0_C T1_C Q_load_kW Q_req_kW Q_act_kW Q_FC_max_kW Q_DX_max_kW V_req_m3_s'.split()
            invariants=cols+(['COP','P_cool_kW'] if source=='FC' else [])
            for j,(a,b) in enumerate(zip(x,y,strict=True)):
                row=a['segments'][0]
                other=b['segments'][0]
                same=invariants if j<12 else cols+['COP','P_cool_kW']
                require(all(row[k]==other[k] for k in same),('invariance',group,j))
                require(row['mode']==(source if j<12 else 'DX'),('branch',group,j))
                if j<12:
                    require(row['T_out_C']==-5 and other['T_out_C']==-5,'actual weather')
                else:
                    require(row['T_out_C']==35 and math.isclose(row['COP'],4.,abs_tol=1e-6,rel_tol=1e-9),'rating not recovered')
                if j<12 and source=='DX':
                    require(other['P_cool_kW']<row['P_cool_kW'],'no DX response')
                else:
                    require(a['E_cool_kWh']==b['E_cool_kWh'],'unrelated energy changed')
            def record(run):
                h=run[0]['segments'][0]
                values={k:h[k] for k in cols+['COP','P_cool_kW','T_out_eff_C']}
                values.update(kWh_60s=math.fsum(row['E_cool_kWh'] for row in run[:12]),
                              rated_point_COP=run[12]['segments'][0]['COP'])
                return values
            pair=[record(x),record(y)]
            pairs[group]=dict(floor_15=pair[0],floor_10=pair[1],eta=first['eta'],
                              invariant_fields=invariants,changed_at_s=0 if source=='DX' else None,
                              delta_power_kW=pair[1]['P_cool_kW']-pair[0]['P_cool_kW'],
                              delta_kWh_60s=pair[1]['kWh_60s']-pair[0]['kWh_60s'])
    return pairs


# Each semantic perturbation targets a single expression or decision in a copy.
# No edited source survives the TemporaryDirectory context.
MUTATIONS={
    'ignored_cop':('settings21.py','effective','fixed_DX_10',1,0,{'COP','T_out_eff_C','P_cool_kW'}),
    'wrong_weather':('cooling21.py','heat','fixed_DX_10',1,0,{'Q_load_kW'}),
    'forced_dx':('cooling21.py','choose','B',15,14,{'mode'}),
    'fixed_center':('cooling21.py','choose','A',6,5,{'mode'}),
}


def edit(folder,tag):
    name,fn,*_=MUTATIONS[tag]
    path=folder/name
    text=path.read_text('utf8')
    original=hash_file(path)
    tree=ast.parse(text)
    nodes=[x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name==fn]
    require(len(nodes)==1,'cannot find '+fn)
    node=nodes[0]
    lines=text.splitlines(keepends=True)
    if tag=='ignored_cop':
        changed=[p for p in ast.walk(node) if isinstance(p,ast.Return)]
        require(len(changed)==1,'efficiency target')
        p=changed[0]
        lines[p.lineno-1:p.end_lineno]=[' '*p.col_offset+'return max('+node.args.args[1].arg+', 15.)\n']
    elif tag=='wrong_weather':
        p=node.body[0]
        lines.insert(p.lineno-1,' '*p.col_offset+'to = c.effective(to)\n')
    elif tag=='forced_dx':
        changed=[p for p in node.body if isinstance(p,ast.Return)]
        require(len(changed)==1,'source target')
        p=changed[0]
        lines.insert(p.lineno-1,' '*p.col_offset+'if 0 < dx < req and 0 < fc < req: mode = "DX"\n')
    elif tag=='fixed_center':
        changed=[p for p in ast.walk(node) if isinstance(p,ast.Attribute) and p.attr=='center']
        require(bool(changed),'no center in selector')
        for p in sorted(changed,key=lambda z:(z.lineno,z.col_offset),reverse=True):
            raw=lines[p.lineno-1].encode()
            lines[p.lineno-1]=(raw[:p.col_offset]+b'17.0'+raw[p.end_col_offset:]).decode()
    else:
        raise ValueError('unknown perturbation')
    updated=''.join(lines)
    compile(updated,name,'exec')
    path.write_text(updated,encoding='utf8',newline='\n')
    require(hash_file(path)!=original,'mutation ineffective')
    return dict(file=name,function=fn,before=original,mutant=hash_file(path))


def challenge(dest,fixtures,tag):
    _,_,case,n,index,keys=MUTATIONS[tag]
    folder=dest/tag
    folder.mkdir()
    sub=deepcopy(fixtures[case])
    sub['trajectory']=sub['trajectory'][:n]
    inp=folder/'input.json'
    save(inp,[sub])
    with TemporaryDirectory(prefix='trial_',dir=folder) as tmp:
        src=Path(tmp)/'src'
        shutil.copytree(SRC,src,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        record=edit(src,tag)
        result=folder/'mutant.json'
        invoke(folder,'emit_log','emit.py',src,inp,result)
        require(read(result)['hashes'][record['file']]==record['mutant'],'wrong copy executed')
        invoke(folder,'check_log','oracle.py',inp,result,folder/'comparison.json',expected=2)
        evidence=read(folder/'comparison.json')['cases'][case]
        first=evidence['first']
        require(not evidence['ok'] and first and first['key'] in keys and first['index']==index,
                ('wrong detection',tag,first))
        require(first['actual']!=first['expected'],'failure without divergence')
        require(hash_file(SRC/record['file'])==record['before'],'original changed')
        # Restore the sole modified file in the disposable model and re-execute.
        shutil.copyfile(SRC/record['file'],src/record['file'])
        clean=folder/'restored.json'
        invoke(folder,'restore_log','emit.py',src,inp,clean)
        require(read(clean)['hashes'][record['file']]==record['before'],'restore failed')
        invoke(folder,'recheck_log','oracle.py',inp,clean,folder/'restored_comparison.json')
        after=read(folder/'restored_comparison.json')['cases'][case]
        require(after['ok'] and after['first'] is None,'restored reference differs')
        record.update(fixture=case,first=first,elapsed_s=index*5,
                      failure_count=evidence['mismatch_count'],restored=after['ok'],
                      restored_checks=after['checks'])
    require(not Path(tmp).exists(),'temporary copy retained')
    return record


def evaluate(candidate,dest,summary):
    source=fingerprint()
    initial=read(candidate/'summary.json')
    require(initial['stage']=='candidate' and initial['ok'] and initial['source']==source,
            'a successful initial candidate run with matching code is required')
    summary.update(version='cooling21/2.1.2',candidate=candidate.relative_to(ROOT).as_posix(),
                   source=source,interpreter=sys.version.split()[0],
                   test_sources={p.name:hash_file(p) for p in sorted(HERE.glob('*.py'))})
    fixtures={t['name']:t for t in cases(read(ROOT/'configs/C.json'))}
    inp=dest/'inputs.json'
    save(inp,list(fixtures.values()))
    out=dest/'outputs.json'
    invoke(dest,'emit_log','emit.py',SRC,inp,out)
    invoke(dest,'compare_log','oracle.py',inp,out,dest/'comparison.json')
    baseline=read(dest/'comparison.json')
    require(baseline['ok'],'independent mismatch')
    summary.update(checks=baseline['checks'],steps=baseline['steps'])
    for name in ('A','B'):
        v=baseline['cases'][name]
        require(v['steps']==100 and v['switches']>=2 and set(v['mode_counts'])=={'FC','DX'},
                ('insufficient trajectory',name))
        branches=v['branch_counts']
        must={'only','dual','sufficient','policy'}|({'locked','dual_tie'} if name=='A' else {'dual_electric'})
        require(must<=set(branches),('inactive branch',name,must-set(branches)))
    compare=contrast(fixtures,read(out))
    save(dest/'pairs.json',compare)
    summary['pairs']=len(compare)
    summary['mutations']={}
    for tag in MUTATIONS:
        summary['mutations'][tag]=challenge(dest,fixtures,tag)
    require(source==fingerprint(),'source changed during replay')
    invoke(dest,'fresh_log','emit.py',SRC,inp,dest/'fresh.json')
    require(hash_file(out)==hash_file(dest/'fresh.json'),'production output changed')
    summary['fresh_output_sha256']=hash_file(out)
    summary['ok']=True


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--candidate',required=True,type=Path)
    args=parser.parse_args()
    dest=args.out.resolve()
    require(dest.parent==ROOT/'runs' and dest.name.startswith('reckon'),'new runs/reckon* directory required')
    dest.mkdir(exist_ok=False)
    summary=dict(ok=False)
    try:
        evaluate(args.candidate.resolve(),dest,summary)
        print('independent',summary['steps'],'steps',summary['checks'],'checks',
              len(summary['mutations']),'targeted detections and recoveries')
    except Exception as e:
        summary['error']=str(e).replace(str(ROOT),'.')
        raise
    finally:
        save(dest/'summary.json',summary)


if __name__=='__main__':
    main()
