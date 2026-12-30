"""Rebuild the evidence from the frozen local study, fail closed, never fit."""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import subprocess
import sys
import traceback

from baseline import E, CONTRACT, dump, manifest, sha
from checks import HERE, EXPECT, require

LEVELS = ['B'+str(i) for i in range(6)]


def run(*args):
    cmd = [sys.executable, '-B', '-X', 'utf8', str(HERE/args[0]), *args[1:]]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf8')
    if result.returncode:
        raise RuntimeError(f"{args} exited {result.returncode}\n"+result.stdout)
    print(result.stdout.strip() or str(args)+' PASS', flush=True)


def each(script):
    failures = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {l:pool.submit(run,script,l) for l in LEVELS}
        for l,job in jobs.items():
            try:
                job.result()
            except Exception as exc:
                failures.append(str(exc))
    require(not failures, '\n'.join(failures))


def read(p):
    return json.loads(p.read_bytes())


def summarize():
    rows = []
    features = {v['feature_name']:v for v in read(CONTRACT)['features']}
    dictionary = {}
    for i,level in enumerate(LEVELS):
        folder = E/level
        c, a = read(folder/'comparison.json'),read(folder/'actual.json')
        neg = read(folder/'negative.json')
        require(c['status']=='PASS' and c['n_over_tolerance']==0 and c['all_finite']
                and c['n_history']==EXPECT['B']['non_self_confirmatory'][i]
                and c['n_grid']==EXPECT['C']['references'][i]*101
                and c['n_manual']==len(a['cases'])==c['n_cases']
                and c['sha256']==a['identity']['sha256'] and a['trees']==EXPECT['A']['trees'][i]
                and c['rtol']==EXPECT['rtol'] and c['atol']==EXPECT['atol'],level)
        require(all(v['exact'] for v in a['exact_calls']) and a['diagnosis_disabled_same']
                and a['no_history_or_legacy'] and len(neg)>40,level+' guards')
        if level == 'B5':
            require(sum(k.startswith('regression ') for k in neg)>=4, 'missing correction regressions')
        keep = ['level','support','candidate_id','sha256','n_history','history_max_abs_diff',
                'history_direct_max_abs_diff','n_grid_curves','n_grid','grid_max_abs_diff','grid_min',
                'grid_max','n_grid_nonpositive','n_grid_gt_one','n_cases','cases_max_abs_diff',
                'manual_max_abs_diff','n_over_tolerance']
        row = {k:c[k] for k in keep}
        row.update(columns=len(c['columns']),trees=a['trees'],trace_calls=len(a['exact_calls']),
                   negative_and_fault_checks=len(neg),single_batch_max_abs_diff=a['single_batch_max_abs_diff'])
        row.update({k:a['cases']['example_'+k]['k'] for k in ('0','473','99','1')})
        row.update({key:'PASS' for key in 'ABCDEF'})
        rows.append(row)
        dictionary[level] = [dict(position=j+1,**({key:features[col][key] for key in
            ['feature_name','kind','dtype','canonical_unit','formula','structural_na_rule','unknown_rule']}
            if col!='rho_request' else dict(feature_name=col,kind='numeric',dtype='float64',
            canonical_unit='ratio',formula='external input [0,1]',structural_na_rule='none',unknown_rule='required')))
            for j,col in enumerate(c['columns'])]
    dump(E/'ordered_features.json',dictionary)
    with (E/'acceptance.csv').open('w', encoding='utf-8-sig', newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    sums = {key:sum(row[key] for row in rows) for key in ('n_history','n_grid','n_cases','n_over_tolerance',
            'negative_and_fault_checks','n_grid_nonpositive','n_grid_gt_one','trace_calls')}
    require(sums['n_history']==2454 and sums['n_grid']==216645 and sums['n_over_tolerance']==0, sums)
    return sums


def main():
    dump(E/'status.json', {'status':'RUNNING'})
    run('baseline.py')
    each('actual.py')
    run('actual.py','alternate')
    # No read of archived answers until every actual record has been written.
    each('independent.py')
    run('baseline.py','after')
    total=summarize()
    before=read(E/'original_before.json')
    after=manifest()
    dump(E/'original_after.json', after)
    changes=[p for p in sorted(set(before)|set(after)) if before.get(p)!=after.get(p)]
    require(not changes,changes)
    sources={p.name:sha(p) for p in sorted(HERE.glob('*.py'))}
    total.update(status='PASS',levels=LEVELS,original_files=len(before),original_changes=changes,
                 old_api_unchanged=True,code=sources, expectations_sha256=sha(HERE/'expectations.json'))
    dump(E/'status.json',total)
    # Separate list for the new directory (exclude the manifest itself and interpreter caches).
    output=E/'revision_2_manifest.json'
    dump(output,{p.relative_to(HERE).as_posix():sha(p) for p in sorted(HERE.rglob('*'))
                 if p.is_file() and p!=output and '__pycache__' not in p.parts})
    print('PASS', {k:v for k,v in total.items() if k!='code'}, flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        reason = traceback.format_exc()
        dump(E/'status.json',{'status':'FAIL','reason':reason})
        dump(E/'issues'/('failed_'+__import__('hashlib').sha256(reason.encode()).hexdigest()[:12]+'.json'),
             {'reason':reason})
        raise
