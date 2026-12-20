"""Check the published Node_step2 tables. Standard library only. No network or writes."""
import csv, hashlib, json, math, statistics, sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from query import query

def require(ok, note):
    if not ok:
        raise ValueError(note)

def near(a, b, label):
    require(math.isclose(float(a), float(b), abs_tol=1e-7, rel_tol=1e-8), label)

def rows(name):
    with (ROOT/name).open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def index(name, key):
    records = rows(name)
    result = {r[key]: r for r in records}
    require(len(records) == len(result) and '' not in result, name)
    return result

def main():
    manifest = json.loads((ROOT/'reproducibility/public_manifest.json').read_bytes())
    files = manifest['files']
    require(len(files) == manifest['count'], 'manifest length')
    for name, expected in files.items():
        path = (ROOT/name).resolve()
        require(path.is_relative_to(ROOT) and path.is_file(), name)
        data = path.read_bytes()
        require(len(data)==expected['bytes'] and hashlib.sha256(data).hexdigest()==expected['sha256'], name)
        if name.endswith('.csv'):
            require(len(rows(name))==expected['rows'], name+' row count')
    print('Files verified by SHA-256:', len(files))
    catalog = index('coverage_matrix.csv', 'target_id')
    require(Counter(r['denominator'] for r in catalog.values()) ==
            {'core':172, 'diagnostic':172, 'server_case':20, 'rack':2}, 'matrix denominators')
    core = {k:r for k,r in catalog.items() if r['denominator']=='core'}
    plan = index('planning_values.csv','target_id')
    lookup = index('planning_lookup.csv','device_id')
    params = index('analysis_parameters.csv','parameter_id')
    sources = index('source_register.csv','source_id')
    require(core.keys()==plan.keys() and len(lookup)==43 and len(params)==199, 'coverage keys')
    for p in params.values():
        require(p['source_id'] in sources and float(p['mid_W'])>0, p['parameter_id'])
        if p['grade']=='C':
            require(p['target_measured']=='False' and params[p['donors']]['state']==p['state'], p['parameter_id'])
    for target, r in core.items():
        w = plan[target]
        g = r['grade']
        require((r['parameter_id'],g)==(w['parameter_id'],w['grade']), target)
        card = lookup[r['device_id']]
        require(card[r['state']+'_grade']==g and card[r['state']+'_W']==w['planning_W_rounded'],target)
        if g=='D':
            require(not w['mid_W'] and not w['parameter_id'] and bool(w['gap_reason']),target)
        else:
            p = params[r['parameter_id']]
            require((p['state'],p['device_id'],p['grade'])==(r['state'],r['device_id'],g),target)
            near(p['mid_W'],w['mid_W'],target)
    for summary in rows('coverage_summary.csv'):
        if summary['group_by']!='all':
            continue
        state = summary['state']
        group = [r for r in core.values() if state=='all' or r['state']==state]
        counts = Counter(r['grade'] for r in group)
        require(len(group)==int(summary['targets'])==int(summary['searched']), state)
        for code in ('A','B','C','D','AB','ABC'):
            require(sum(counts[g] for g in code)==int(summary[code]),state+' '+code)
    grade = Counter(r['grade'] for r in core.values())
    require(grade=={'A':15,'B':22,'C':10,'D':125},'fixed snapshot')
    changes = [r for r in rows('coverage_changes.csv') if r['denominator']=='core']
    by_round = [sum(r['grade_'+n]!='D' for r in changes) for n in '012']
    require(by_round==[16,27,47], 'rounds')
    print('Board targets:',len(core), dict(grade), 'coverage by round:', by_round)
    pairs = rows('analysis_pairs.csv')
    both = {d for d,r in lookup.items() if r['S0_grade']!='D' and r['S1_grade']!='D'}
    observed = {r['device_id'] for r in pairs if r['grade'] in ('A','B') and r['comparable']=='True'}
    direct = {r['device_id'] for r in pairs if r['grade']=='A' and r['comparable']=='True'}
    require(direct<=observed<=both and (len(direct),len(observed),len(both))==(2,4,8),'pairs')
    for p in pairs:
        difference = float(p['S1_W'])-float(p['S0_W'])
        near(difference,p['delta_W'],p['pair_id'])
        near(difference/int(p['cards']),p['delta_per_card_W'],p['pair_id'])
    windows = rows('audit/control_windows.csv')
    example = next(r for r in pairs if r['pair_id']=='A1_multi_gpu_tp4_baseline')
    # Window rows retain the upstream filename. Source IDs also carry a study prefix.
    original = urlsplit(sources[example['source_id']]['url']).path.rsplit('/',1)[-1]
    for phase, field in [('bare_idle','S0_W'), ('tp4_baseline','S1_W')]:
        selected = [x for x in windows if x['file']==original and x['condition']==phase
                    and x['device_key'] in example['devices'].split(',')]
        require(len(selected)==len({x['device_key'] for x in selected})==4,phase)
        near(sum(float(x['mean_W']) for x in selected),example[field],phase)
    near(example['delta_per_card_W'],53.8784375,'H100')
    require(not query('P06','S1')['available'] and not query('P13','pair')['available'], 'no imputation')
    print('Direct, observed, both ends:',len(direct),len(observed),len(both),'H100 TP4 delta W/card:',round(float(example['delta_per_card_W']),5))
    units = [r for r in rows('audit/loo_inputs.csv') if r['study']=='A4_post']
    require(len(units)==7, 'post-work cards')
    estimates = {r['target']:r for r in rows('analysis_holdouts.csv') if
                 (r['study'],r['method'],r['holdout'])==('A4_post','cap_ratio','product_group')}
    errors = []
    for t in units:
        donors = defaultdict(list)
        for x in units:
            if x['product_group']!=t['product_group']:
                donors[x['product_group']].append(x)
        ratios = [sum(float(x['actual_W']) for x in pool)/sum(float(x['cap_W']) for x in pool)
                  for pool in donors.values()]
        y = statistics.median(ratios)*float(t['cap_W'])
        actual = float(t['actual_W'])
        near(y,estimates[t['device_id']]['pred_W'],t['device_id'])
        errors.append((abs(y-actual),100*abs(y-actual)/actual))
    summary = next(r for r in rows('analysis_holdout_summary.csv') if
                   (r['study'],r['method'],r['holdout'])==('A4_post','cap_ratio','product_group'))
    mae,mape = (statistics.mean(pair[i] for pair in errors) for i in (0,1))
    near(mae,summary['MAE_W'],'MAE')
    near(mape,summary['MAPE_pct'],'MAPE')
    print(f'M-post cap ratio, 7 targets: MAE {mae:.2f} W/card, MAPE {mape:.2f}%')
    cases = [r for r in rows('analysis_server_bases.csv') if r['case_id'].startswith('N')]
    require(len(cases)==10 and sum(bool(r['mid_W']) for r in cases)==6 and not any(r['N0_W'] for r in cases),'node baselines')
    scenarios = index('analysis_scenarios.csv','scenario_id')
    for scenario in ('02','02-abs'):
        expected = (100*1000 + 500*(500-72) + 200*(126-72) + 15000 + 10000)/1000
        near(scenarios[scenario]['mid'],expected,scenario)
        require(scenarios[scenario]['unit']=='kW',scenario)
    print('Server cases: Nb 6/10, N0 0/10. Mixed example:',expected,'kW')
    print('PASS: public results, not a replay of unpublished raw measurements.')

if __name__=='__main__':
    main()
