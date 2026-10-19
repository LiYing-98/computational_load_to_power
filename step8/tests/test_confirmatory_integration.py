"""Exercise actual 16-request predict/freeze/evaluate path on isolated synthetic rows."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import joblib
import pandas as pd
from step8.scripts.context import Context
from step8.scripts.sources import write_json, sha256
from step8.scripts.contract import LEVELS
from step8.scripts.splits import IDENTITY
from step8.tests import test_development


class ConfirmatoryIntegrationTests(unittest.TestCase):
    def test_all_six_and_ten_predictions_precede_outcome_read_and_tampering_fails(self):
        from step8.scripts import confirmatory as api
        from step8.scripts.engine import build_pipeline, fit_pipeline
        scratch = Path(__file__).resolve().parents[1]/'.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            repo=Path(tmp); (repo/'step8').mkdir(); ctx=Context(repo,repo/'step8')
            data,spec,_=test_development.DevelopmentTests().fixture()
            train=data[IDENTITY+spec['columns']]
            pipeline=build_pipeline('Ridge', {'alpha':1.}, spec)
            fit_pipeline(pipeline,train,data.P_total.to_numpy())
            X=train.iloc[:2].copy()
            X['paper_row_id']=['conf1','conf2']; X['run_key']=['synthetic/conf1','synthetic/conf2']
            X['diag_model_id']=['heldout1','heldout2']
            labels=X[IDENTITY+['x_hardware_num_gpus']].copy(); labels['P_total']=[100.,200.]
            label_path=ctx.output_path('01_data/03_targets/confirmatory/y_total.parquet')
            label_path.parent.mkdir(parents=True); labels.to_parquet(label_path,index=False)
            meta=X[['run_key']].assign(split='confirmatory',x_protocol_task='synthetic',diag_architecture_class='synthetic')
            master=ctx.output_path('01_data/02_master/paper_master_all_features.parquet')
            master.parent.mkdir(parents=True); meta.to_parquet(master,index=False)
            candidates=[]; fits=[]; bindings=[]
            for level in LEVELS:
                relative=f'07_final_fit/{level}'
                dest=ctx.output_path(relative+'/full_fit/model_pipeline.joblib')
                dest.parent.mkdir(parents=True); joblib.dump(pipeline,dest)
                fits.append(dict(fit_id=level,source_experiment_id=level,level=level,algorithm='Ridge',target_strategy='T-total',support_id='D',relative_dir=relative))
                bindings.append(dict(role='Candidate_'+level,fit_id=level,source_experiment_id=level))
                candidates.append(dict(level=level,algorithm='Ridge',target_strategy='T-total',support_id='D',mae_total_w=20.,rmse_total_w=25.))
                xname=f'01_data/04_model_inputs/confirmatory/{level}/X.parquet'
                xp=ctx.output_path(xname); xp.parent.mkdir(parents=True); X.to_parquet(xp,index=False)
                write_json(xp.parent/'data_manifest.json',dict(x_path=xname,x_sha256=sha256(xp)))
            comparators=[]
            for a,b in zip(LEVELS,LEVELS[1:]):
                transition=a+'_to_'+b
                comparators.append(dict(transition=transition,level_a=a,level_b=b,development='D',confirmatory='C',algorithm='Ridge',target_strategy='T-total'))
                bindings += [dict(role=transition+'/A',fit_id=a,source_experiment_id=a), dict(role=transition+'/B',fit_id=b,source_experiment_id=b)]
            write_json(ctx.output_path('06_candidate_lock/per_level_candidates.json'),dict(candidates=candidates))
            write_json(ctx.output_path('06_candidate_lock/transition_comparators.json'),dict(comparators=comparators))
            write_json(ctx.output_path('06_candidate_lock/candidate_lock_receipt.json'),dict(synthetic=True))
            write_json(ctx.output_path('07_final_fit/all_final_fits_receipt.json'),dict(synthetic=True))
            for name in ('metrics','comparisons','audit_development','selection'):
                dest=ctx.output_path(f'scripts/{name}.py'); dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(Path(api.__file__).with_name(name+'.py'),dest)
            registry=dict(supports={'C':dict(members=X[IDENTITY].to_dict('records'))},
                          level_supports={level:dict(confirmatory='C') for level in LEVELS})
            final=dict(content_sha256='synthetic-final',fits=fits,bindings=bindings,feature_specs={level:spec for level in LEVELS})
            stage=dict(content_sha256='synthetic-stage')
            original=pd.read_parquet
            reads=[]
            def guarded(path,*args,**kwargs):
                if Path(path)==label_path:
                    reads.append('outcome')
                    self.assertTrue(ctx.output_path('08_confirmatory/predictions_frozen_receipt.json').is_file())
                return original(path,*args,**kwargs)
            with patch.object(api,'verify_final_authority',return_value=(registry,stage,final,{})), \
                 patch.object(api,'verify_stage',return_value=(registry,stage)), \
                 patch.object(api,'verify_lock',return_value={}), patch.object(api.pd,'read_parquet',side_effect=guarded):
                frozen=api.predict_confirmatory(ctx)
                self.assertEqual(frozen['prediction_count'],16)
                self.assertEqual(reads,[])
                result=api.evaluate_confirmatory(ctx)
                self.assertEqual(reads,['outcome'])
                self.assertEqual(result['main_candidates'],6)
                self.assertEqual(result['paired_transitions'],5)
                self.assertEqual(api.evaluate_confirmatory(ctx),result)
                self.assertEqual(reads,['outcome'])
                path=ctx.output_path(frozen['records'][-1]['relative_path'])
                bad=original(path); bad['y_pred_total']+=1.; bad.to_parquet(path,index=False)
                with self.assertRaisesRegex(ValueError,'hash'):
                    api.verify_prediction_freeze(ctx)


if __name__=='__main__':
    unittest.main()
