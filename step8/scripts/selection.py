"""Six independent Development-only candidates and five B-optimal paired comparators."""
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from .context import Context
from .contract import LEVELS
from .engine import ALGORITHMS
from .registry import TARGETS, verify_stage
from .sources import canonical_hash, sha256, write_json
from .process_lock import ProcessLease
from .comparisons import require_audited
from .viewing_gate import verify_review

TIE_RULE = ['mae_total_w','rmse_total_w','mae_model_equal_w','absolute_bias','algorithm','target_strategy']


def select_winner(records, level, support_id):
    if any(row['level'] != level or row['support_id'] != support_id for row in records):
        raise ValueError('candidate selection used different support/level')
    if any(row['algorithm'] not in ALGORITHMS or row['target_strategy'] not in TARGETS for row in records):
        raise ValueError('unregistered selection algorithm/target')
    candidates = [row for row in records if row['algorithm'] != 'DummyMean']
    expected = {(algorithm,target) for algorithm in ALGORITHMS if algorithm != 'DummyMean' for target in TARGETS}
    if len(candidates) != 14 or {(row['algorithm'],row['target_strategy']) for row in candidates} != expected:
        raise ValueError('selection requires complete7 independent algorithms x2targets, no duplicate/missing combination')
    def rank(row):
        values = [float(row[key]) for key in ('mae_total_w','rmse_total_w','mae_model_equal_w','bias_total_w')]
        if not all(math.isfinite(value) for value in values):
            raise ValueError('nonfinite candidate metric')
        return (*values[:3],abs(values[3]),row['algorithm'],row['target_strategy'])
    ranked = sorted(candidates,key=rank)
    best = dict(ranked[0])
    best['selection_tie_break_reason'] = next(name for name,a,b in zip(TIE_RULE,rank(ranked[0]),rank(ranked[1])) if a!=b)
    best['selection_rule'] = TIE_RULE
    best['competing_combinations'] = 14
    return best


def verify_lock(ctx):
    receipt = json.loads(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json').read_text(encoding='utf-8'))
    if receipt['status'] != 'PASS' or receipt['global_primary_level'] is not None:
        raise ValueError('invalid candidate lock status/Primary')
    if receipt['base']['selection_code_sha256'] != sha256(Path(__file__)):
        raise ValueError('selection code changed after lock')
    if receipt['base']['viewing_gate_code_sha256'] != sha256(Path(__file__).with_name('viewing_gate.py')):
        raise ValueError('viewing gate code changed after lock')
    for name,digest in receipt['files'].items():
        if sha256(ctx.output_path(name)) != digest:
            raise ValueError('candidate lock artifact hash mismatch')
    return receipt


def lock_candidates(ctx):
    with ProcessLease(ctx,'canonical Development candidate locks'):
        registry,stage = verify_stage(ctx)
        existing = ctx.output_path('06_candidate_lock/candidate_lock_receipt.json')
        if existing.exists():
            return verify_lock(ctx)
        for folder in ('07_final_fit','08_confirmatory'):
            if any(path.is_file() for path in ctx.output_path(folder).rglob('*')):
                raise ValueError('downstream fits/predictions exist before complete locks')
        for name in ('main','matched'):
            require_audited(ctx,name,[d for d in registry['experiments'] if d['stage']==name])
        comparison_path = ctx.output_path('reports/development_comparisons_receipt.json')
        comparison = json.loads(comparison_path.read_text(encoding='utf-8'))
        if comparison['status'] != 'PASS' or comparison['feature_pairs'] != len(registry['feature_pairs']) or comparison['target_pairs'] != len(registry['target_pairs']):
            raise ValueError('all paired comparisons must be complete before locks')
        for name,digest in comparison['outputs'].items():
            if sha256(ctx.output_path(name)) != digest:
                raise ValueError('comparison artifact hash mismatch before lock')
        comparison_freeze=json.loads(ctx.output_path('00_protocol/comparison_stage_freeze.json').read_text(encoding='utf-8'))
        if comparison_freeze['code_sha256']!=sha256(ctx.output_path('scripts/comparisons.py')):
            raise ValueError('comparison code changed after analysis')
        viewing = verify_review(ctx,'reports/development_viewing_verification.json')
        if viewing['status'] != 'PASS' or not viewing['visual_review_complete'] or not viewing['all_cells_verified']:
            raise ValueError('Development workbook full cell/visual QA required before locks')
        base = dict(stage_sha256=stage['content_sha256'], registry_sha256=registry['content_sha256'],
                    contract_sha256=sha256(ctx.output_path('02_feature_engineering/feature_contract.json')),
                    split_sha256=sha256(ctx.output_path('03_splits/split_freeze.json')),
                    pool_sha256=sha256(ctx.output_path('00_protocol/sampled_hyperparameter_candidates.json')),
                    comparison_receipt_sha256=sha256(comparison_path),
                    selection_code_sha256=sha256(Path(__file__)),
                    viewing_gate_code_sha256=sha256(Path(__file__).with_name('viewing_gate.py')),
                    viewing_verification_sha256=sha256(ctx.output_path('reports/development_viewing_verification.json')),
                    modeling_code=stage['code'], global_primary_level=None, selection_rule=TIE_RULE)
        records = []
        definitions = {d['experiment_id']:d for d in registry['experiments']}
        for definition in registry['experiments']:
            metrics_path = ctx.output_path(definition['relative_dir']+'/overall_metrics.json')
            records.append(dict(definition,**json.loads(metrics_path.read_text(encoding='utf-8'))))
        per_level = []
        for level in LEVELS:
            sid = registry['level_supports'][level]['development']
            best = select_winner([row for row in records if row['level']==level and row['support_id']==sid],level,sid)
            best['candidate_name'] = 'Candidate_'+level
            best['development_support'] = registry['supports'][sid]
            csid = registry['level_supports'][level]['confirmatory']
            best['confirmatory_expected_support'] = registry['supports'][csid]  # metadata only
            best['feature_schema_sha256'] = sha256(ctx.output_path(f'01_data/04_model_inputs/development/{level}/data_manifest.json'))
            best['oof_metrics_file_sha256'] = sha256(ctx.output_path(best['relative_dir']+'/overall_metrics.json'))
            per_level.append(best)
        comparators = []
        for transition in registry['transitions']:
            a,b,sid = transition['level_a'],transition['level_b'],transition['development']
            best = select_winner([row for row in records if row['level']==b and row['support_id']==sid],b,sid)
            pair = next(pair for pair in registry['feature_pairs'] if pair['transition']==transition['transition']
                        and pair['algorithm']==best['algorithm'] and pair['target_strategy']==best['target_strategy'])
            comparators.append(dict(transition,algorithm=best['algorithm'],target_strategy=best['target_strategy'],
                                    experiment_a=pair['experiment_a'],experiment_b=pair['experiment_b'],
                                    higher_level_oof_metrics={key:best[key] for key in ('mae_total_w','rmse_total_w','mae_model_equal_w','bias_total_w')},
                                    selection_tie_break_reason=best['selection_tie_break_reason'],
                                    development_support=registry['supports'][sid],
                                    confirmatory_expected_support=registry['supports'][transition['confirmatory']],
                                    training_rule='A and B independently tune original pool on identical D_AB',
                                    evaluation_rule='same fixed C_AB, no Confirmatory algorithm/target reselection'))
        if len(per_level)!=6 or len(comparators)!=5:
            raise ValueError('incomplete six candidates/five comparators')
        write_json(ctx.output_path('00_protocol/selection_stage_freeze.json'),base,immutable=True)
        per_path='06_candidate_lock/per_level_candidates.json'
        comparator_path='06_candidate_lock/transition_comparators.json'
        write_json(ctx.output_path(per_path),dict(base,candidates=per_level),immutable=True)
        write_json(ctx.output_path(comparator_path),dict(base,comparators=comparators),immutable=True)
        report = '# Development-only candidate selection\n\nNo global Primary level. Fixed Confirmatory is historically exposed; no Confirmatory outcomes used for these locks.\n\n'
        report += '|Level|Algorithm|Target|Dev rows/models|OOF MAE(W)|Tie reason|\n|---|---|---|---|---|---|\n'
        for row in per_level:
            support=row['development_support']
            report+=f'|{row["level"]}|{row["algorithm"]}|{row["target_strategy"]}|{support["n_rows"]}/{support["n_models"]}|{row["mae_total_w"]:.6g}|{row["selection_tie_break_reason"]}|\n'
        report+='\nFive B-optimal same-algorithm/same-target transition comparators:\n\n'
        for row in comparators:
            report+=f'- {row["transition"]}: {row["algorithm"]}, {row["target_strategy"]}; both train on {row["development"]}, evaluate on {row["confirmatory"]}.\n'
        report_path=ctx.output_path('06_candidate_lock/candidate_selection_report.md')
        if report_path.exists() and report_path.read_text(encoding='utf-8')!=report:
            raise ValueError('immutable selection report changed')
        report_path.parent.mkdir(parents=True,exist_ok=True)
        if not report_path.exists():
            report_path.write_text(report,encoding='utf-8',newline='\n')
        receipt=dict(status='PASS',created_at_utc=datetime.now(timezone.utc).isoformat(),
                     candidate_count=6,comparator_count=5,global_primary_level=None,base=base,
                     files={name:sha256(ctx.output_path(name)) for name in
                            (per_path,comparator_path,'06_candidate_lock/candidate_selection_report.md','00_protocol/selection_stage_freeze.json')},
                     confirmatory_predictions_exist=False,confirmatory_outcomes_used=False)
        write_json(existing,receipt,immutable=True)
        return verify_lock(ctx)


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    receipt=lock_candidates(Context(root,root/'step8'))
    print(json.dumps({key:value for key,value in receipt.items() if key not in ('files','base')},indent=2))
