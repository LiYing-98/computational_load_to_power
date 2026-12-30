"""One-command, inference-only acceptance. Every required subprocess must succeed."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

from .inventory import HERE, LEVELS, REPO, digest, environment, inventory, read, save

OUT = HERE/'evidence'


def invoke(module, *args):
    command = [sys.executable,'-B','-X','utf8','-m','step8.revision.' + module,*map(str,args)]
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', OMP_NUM_THREADS='1')
    result = subprocess.run(command, cwd=REPO, env=env, capture_output=True, encoding='utf-8')
    if result.returncode:
        raise RuntimeError(f'{module} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}')
    return result.stdout.strip()


def run_layer(level):
    steps = []
    try:
        args = ['--level',level,'--out',OUT]
        for stage in ('exercise','independent'):
            invoke(stage,*args)
            steps.append(stage)
            print(level,stage,'OK',flush=True)
        return dict(steps=steps)
    except Exception as error:
        print(level, str(error)[-500:],flush=True)
        return dict(steps=steps,error=str(error))


def source_hashes():
    return {str(p.relative_to(HERE)):digest(p) for pattern in ('*.py','pins.json','examples/*.json')
            for p in sorted(HERE.glob(pattern))}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def finish_layer(level, result, probe):
    invoke('compare','--level',level,'--out',OUT)
    summary = read(OUT/f'comparison_{level}.json')
    actual = read(OUT/f'actual_{level}.json')
    independent = read(OUT/f'independent_{level}.json')
    before = read(HERE/'baseline/before.json')[level]
    check(probe == before, 'original pipeline probe changed')
    check(actual['pid'] != independent['pid'], 'not independent processes')
    check(before['fit_id'] == actual['fit_id'] and before['sha256'] == independent['model_sha256'],
          'wrong artifact')
    for key, entry in before['original_calls'].items():
        if key in ('new_combination','out_of_range','unseen_category'):
            check(entry['accepted'] and entry['native'] == actual['cases'][key]['native']
                  and entry['total_w'] == actual['cases'][key]['total_w'], 'production output changed')
        else:
            check(actual['invalid_inputs'][key]['rejected'], 'baseline defect is unresolved')
    check(summary['status'] == 'PASS' and summary['over_tolerance'] == 0, 'numeric discrepancy')
    check(not actual['real_nonpositive'] and not summary['nonpositive_history'], 'inspect physical anomaly')
    check(len(actual['artifact_failures']) == 3 and not actual['trace']['fit_calls'], 'audit failure')
    result.update(status='PASS',fit_id=actual['fit_id'],sha256=before['sha256'],example=actual['cases']['new_combination'],
                  n_rows=summary['n_rows'],max_native_diff=summary['max_native_diff'],
                  max_total_diff=summary['max_total_diff'],over_tolerance=summary['over_tolerance'],
                  positive_cases=len(actual['cases']),negative_cases=len(actual['invalid_inputs']),
                  isolated_artifact_errors=len(actual['artifact_failures']),model_opens=len(actual['trace']['model_files']))
    result['steps'].append('compare')
    print(level,'comparison OK',flush=True)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    summary = dict(status='INCOMPLETE', levels={}, failures={}, code=source_hashes())
    save(OUT/'summary.json',summary)
    failures = summary['failures']
    try:
        before = inventory()
        save(OUT/'inventory_before.json',before)
        env = environment()
        save(OUT/'environment.json',env)
        if env['versions'] != env['expected']:
            failures['environment'] = 'frozen package versions differ'
        try:
            invoke('probe', OUT/'probe.json')
        except Exception as exc:
            failures['original_probe'] = str(exc)
        fresh = read(OUT/'probe.json') if (OUT/'probe.json').exists() else {}
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = dict(zip(LEVELS,workers.map(run_layer,LEVELS),strict=True))
        # Never compare cached history if either fresh computation failed.
        for level, result in results.items():
            summary['levels'][level] = result
            try:
                if 'error' in result:
                    raise ValueError(result['error'])
                finish_layer(level,result,fresh[level])
            except Exception as exc:
                result['status'] = 'FAIL'
                failures[level] = str(exc)
        if all(r.get('status') == 'PASS' for r in results.values()):
            invoke('regression','--out',OUT)
            summary['original_tests'] = read(OUT/'regression.json')['original_tests']
        else:
            failures['cross_level'] = 'incomplete layer runs, check layer errors'
        summary['records'] = sum(r.get('n_rows',0) for r in results.values())
        summary['loaded_candidates'] = sum(r.get('model_opens',0) for r in results.values())
        check(summary['records'] == 596 and summary['loaded_candidates'] == 6, 'required 596 rows / 6 models')
    except Exception:
        failures['acceptance'] = traceback.format_exc()
    finally:
        try:
            after = inventory()
            save(OUT/'inventory_after.json',after)
            original = read(HERE/'baseline/originals.json')
            paths = set(original['hashes']) | set(before['hashes']) | set(after['hashes'])
            changed = sorted(path for path in paths if not
                             original['hashes'].get(path) == before['hashes'].get(path) == after['hashes'].get(path))
            summary['freeze'] = dict(files=len(paths),changed=changed,source_code_unchanged=source_hashes()==summary['code'],
                                     git_status_unchanged=before['status_sha256']==after['status_sha256'],
                                     same_branch_and_head=(before['branch'],before['head'])==(after['branch'],after['head']))
            check(not changed and before == after and summary['freeze']['source_code_unchanged'],
                  'frozen inventory, branch, status or implementation changed')
        except Exception:
            failures['freeze'] = traceback.format_exc()
    summary['status'] = 'FAIL' if failures else 'PASS'
    save(OUT/'summary.json',summary)
    print(summary['status'],summary.get('records',0),'rows',json.dumps(failures,ensure_ascii=False),flush=True)
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
