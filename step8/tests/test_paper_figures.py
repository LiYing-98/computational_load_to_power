import importlib.util
from pathlib import Path
import tempfile
import unittest
import pandas as pd


class PaperFigureTests(unittest.TestCase):
    def test_static_scatter_keeps_negative_predictions_and_all_six_panels(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.paper_figures'),'paper renderer missing')
        from step8.scripts.paper_figures import scatter_figure
        rows=[]
        for level in ['L0','L0A','L1','L2','L3','L4']:
            rows.extend([dict(level=level,y_true_total=100.,y_pred_total=-20.,model_id='a'),
                         dict(level=level,y_true_total=200.,y_pred_total=240.,model_id='b')])
        figure=scatter_figure(pd.DataFrame(rows))
        self.assertEqual(len(figure.axes),6)
        for axis in figure.axes:
            self.assertLess(axis.get_ylim()[0],-20.)
            self.assertEqual(len(axis.collections[0].get_offsets()),2)
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            path=Path(tmp)/'synthetic.png';figure.savefig(path)
            self.assertGreater(path.stat().st_size,1000)
        from matplotlib import pyplot as plt
        plt.close(figure)

    def test_all_eight_families_render_from_explicit_sources_without_training(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.paper_figures'),'paper renderer missing')
        from step8.scripts import paper_figures as api
        self.assertTrue(hasattr(api,'render_figures'),'eight-family renderer missing')
        from step8.scripts.engine import ALGORITHMS
        levels=['L0','L0A','L1','L2','L3','L4']
        dev=pd.DataFrame([dict(level=l,algorithm=a,target_strategy=t,mae_total_w=10.,n_rows=20,n_models=5)
                          for l in levels for a in ALGORITHMS for t in ('T-total','G-perGPU')])
        conf=pd.DataFrame([dict(level=l,mae_total_w=12.,mae_total_w_lower=8.,mae_total_w_upper=16.,mae_model_equal_w=13.,
                               mae_model_equal_w_lower=7.,mae_model_equal_w_upper=18.,n_rows=10,n_models=2) for l in levels])
        # A percentile interval is not mathematically required to contain the
        # original point estimate. The renderer must not turn it into a negative
        # error-bar distance or silently move a bound.
        conf.loc[0,'mae_total_w_lower']=13.
        matched=[]
        for a,b in zip(levels,levels[1:]):
            row=dict(transition=a+'_to_'+b)
            for split in ('development','confirmatory'):
                row.update({split+'_delta_mae_row_w':-2.,split+'_delta_mae_model_equal_w':-1.,
                            split+'_row_ci_lower_w':-5.,split+'_row_ci_upper_w':2.,
                            split+'_equal_ci_lower_w':-4.,split+'_equal_ci_upper_w':3.,
                            split+'_n_rows':20 if split=='development' else 10,
                            split+'_n_models':5 if split=='development' else 2})
            matched.append(row)
        gpu=pd.DataFrame([dict(level=l,algorithm='Ridge',target_strategy=t,num_gpus=g,mae_total_w=10.+g)
                          for l in levels for t in ('T-total','G-perGPU') for g in (1,2,4,8)])
        predictions=pd.DataFrame([dict(level=l,y_true_total=100.,y_pred_total=110.,model_id=m) for l in levels for m in ('a','b')])
        models=pd.DataFrame([dict(role='Candidate_'+l,model_id=m,mae_total_w=10.) for l in levels for m in ('a','b')])
        models.loc[0,'mae_total_w']=1000.
        gap=pd.DataFrame([dict(level=l,development_oof_mae_w=10.,confirmatory_mae_w=12.) for l in levels])
        pipeline=pd.DataFrame([dict(stage=s,n_rows=n,n_models=m) for s,n,m in [('Source',565,27),('Development',449,21),('Confirmatory',116,6)]])
        data=dict(pipeline=pipeline,development=dev,confirmatory=conf,matched=pd.DataFrame(matched),gpu=gpu,
                  predictions=predictions,models=models,gap=gap)
        figures=api.render_figures(data,[dict(level=l,algorithm='Ridge') for l in levels])
        self.assertEqual(set(figures),{'figure'+str(i) for i in range(1,9)})
        self.assertTrue(any('2 models' in t.get_text() for t in figures['figure4'].axes[2].get_yticklabels()))
        limits=[ax.get_xlim() for ax in figures['figure7'].axes]
        self.assertTrue(all(limit==limits[0] for limit in limits),'per-model cross-level bars require a common W scale')
        from matplotlib import pyplot as plt
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            for name,fig in figures.items():
                path=Path(tmp)/(name+'.png');fig.savefig(path,dpi=60)
                self.assertGreater(path.stat().st_size,1000)
                plt.close(fig)


if __name__=='__main__':
    unittest.main()
