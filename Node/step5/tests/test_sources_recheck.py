"""Read-only independent checks. Recompute from primary result tables, not the fitting code."""
import csv
from collections import defaultdict
from pathlib import Path
import unittest
import numpy as np

ROOT=Path(__file__).resolve().parents[1]

def stream(name):
    with (ROOT/name).open(encoding='utf-8-sig',newline='')as f:yield from csv.DictReader(f)
def load(name):return list(stream(name))
def grouped(rows,k):
    found=defaultdict(list)
    for row in rows:found[row[k]].append(row)
    return found

def expected_folds(rows):
    """Reconstruct the registered drift design from UTC key sets, with no model imports."""
    hosts = {r['host_id']:(r['gpu_sku'],r['installed_gpus']) for r in stream('orfeo/hosts.csv')}
    by_mask = defaultdict(list)
    for r in rows:
        if (r['source_id'],r['session_id'])!=('O5N','UTC0302'):
            continue
        for m in ('NG','NGC'):
            if float(r['valid_'+m+'_s']) >= (.95-1e-12)*int(r['duration_s']):
                by_mask[r['host_id'],r['duration_s'],m].append(r)
    for z in by_mask.values():
        z.sort(key=lambda r:r['start_utc'])
    def early(z):
        return [r for r in z if r['start_utc'][11:19]<'12:00:00']
    def keys(z):
        return frozenset(r['window_id'] for r in z)
    expected, refusals = {}, set()
    for (h,w,m),same in by_mask.items():
        def record(mode,train,test,budgets,train_mask=m):
            for budget in budgets:
                key=mode,m,train_mask,w,h,str(budget)
                n=len(train) if budget=='all' else budget
                if not test or not n or n>len(train):
                    refusals.add(key)
                else:
                    expected[key] = keys(train[:n]),keys(test)
        first=early(same)
        rest=same[len(first):]
        record('half',first,rest,[1,3,5,'all'])
        record('zero_half',[r for r in first if float(r['max_util_pct'])==0],
               [r for r in rest if float(r['max_util_pct'])==0],[1,3,5,'all'])
        other=[r for donor in hosts if donor!=h and hosts[donor]==hosts[h]
               for r in early(by_mask[donor,w,m])]
        record('held_host',other,rest,['all'])
        if m=='NG':
            record('post5',same[:5],same[5:],[1,3,5])
            if w=='60':
                parents={r['block_id'] for r in same[:5]}
                record('post5_blocks',same[:5],[r for r in same[5:] if r['block_id'] not in parents],[1,3,5])
        else:
            record('own_NG',early(by_mask[h,w,'NG']),rest,['all'],'NG')
    return expected,refusals


def fold_id(row):
    return tuple(row[k] for k in ('regime','mask','training_mask','width_s','host_id','budget'))

class SourceChecks(unittest.TestCase):
    def test_bw_lstsq(self):
        bw={r['window_id']:r for r in stream('evidence/bw_windows.csv')}
        cases=load('validation/bw_predictions.csv')
        self.assertEqual(len(cases),320)
        for x in cases:
            tr=x['train_keys'].split()
            te=x['sample_id'].split('__')
            self.assertFalse(set(tr)&set(te))
            model=x['model_id']
            if model=='Clog_Rmean':parts=(('C','log'),('R','mean'))
            elif model=='Cmean_Rlog':parts=(('C','mean'),('R','log'))
            else:parts=[(a,model.split('_')[1])for a in model.split('_')[0]]
            pred=0.
            for col,m in parts:
                y=[float(bw[z][col+'_W'])for z in tr]
                rates=np.array([int(bw[z]['level'])for z in tr+te])
                basis=np.log2(rates)if m=='log'else rates
                if m in ('mean','median'):yh=np.repeat(getattr(np,m)(y),len(te))
                else:
                    X=np.stack([np.ones(len(basis)),basis],axis=1)
                    yh=X[len(tr):]@np.linalg.lstsq(X[:len(tr)],y,rcond=None)[0]
                pred+=yh[-1]-(yh[0]if len(yh)>1 else 0)
            self.assertAlmostEqual(pred,float(x['predicted_W']),places=7,msg=x['prediction_id'])
    def test_cooling_group(self):
        cases=load('cooling/predictions.csv')
        self.assertEqual(len(cases),64)
        w={r['window_id']:r for r in stream('cooling/windows.csv')}
        for p in cases:
            obs=w[p['sample_id']]
            fit=[w[t]for t in p['train_keys'].split()]
            self.assertTrue(all(z['task']==obs['task']and z['model']!=obs['model']for z in fit))
            self.assertTrue(all((z['host_id']==obs['host_id'])==(p['regime']=='same_host')for z in fit))
            y=getattr(np,p['model_id'])([int(z['N_W'])-int(z['G_W'])for z in fit])
            self.assertAlmostEqual(y,float(p['predicted_W']),places=8)
    def test_extra_integral(self):
        ts={r['window_id']:r for r in stream('extra/windows.csv')}
        by_window=grouped(stream('extra/intervals.csv'),'window_id')
        self.assertEqual(len(ts),195)
        self.assertEqual(set(ts),set(by_window))
        for key,rs in by_window.items():
            self.assertTrue(all(a['offset_stop_s']==b['offset_start_s']for a,b in zip(rs,rs[1:])))
            use=[r for r in rs if r['valid_joint']=='True']
            weights=[float(r['offset_stop_s'])-float(r['offset_start_s'])for r in use]
            self.assertAlmostEqual(sum(weights)/float(ts[key]['duration_s']),float(ts[key]['coverage']),places=7)
            for k in ('N','G','B','C_proxy','R_proxy'):
                if ts[key].get(k+'_W','')=='':continue
                v=np.average([float(r[k+'_W'])for r in use],weights=weights)
                self.assertAlmostEqual(v,float(ts[key][k+'_W']),places=6)
    def test_orfeo_drift(self):
        om={r['window_id']:r for r in stream('orfeo/windows.csv')if r['session_id']=='UTC0302'}
        members=grouped(stream('orfeo/drift_sets.csv'),'set_id')
        fits={r['fit_id']:r for r in stream('orfeo/drift_predictions.csv')}
        remaining={}
        for fit,r in fits.items():
            tr=[om[z['window_id']]for z in members[r['train_set']]]
            te=[om[z['window_id']]for z in members[r['test_set']]]
            remaining[fit]={z['window_id']for z in te}
            self.assertLessEqual(max(z['end_utc']for z in tr),min(z['start_utc']for z in te))
            self.assertTrue(all(float(z['coverage_'+r['training_mask']])>=.95 for z in tr))
            self.assertTrue(all(float(z['coverage_'+r['mask']])>=.95 for z in te))
            self.assertTrue(all((z['host_id']!=r['host_id'])==(r['regime']=='held_host')for z in tr))
            for method in ['median','mean']:
                fn=getattr(np,method)
                for k in ('BCR' if r['training_mask']=='NGC'else'B'):
                    expected=fn([fn([float(z[k+'_'+r['training_mask']+'_W'])for z in q])for q in grouped(tr,'host_id').values()])
                    self.assertAlmostEqual(expected,float(r[method+'_'+k]),places=7)
        for row in stream('orfeo/drift_errors.csv'):
            remaining[row['fit_id']].remove(row['window_id'])
            f=fits[row['fit_id']];r=om[row['window_id']]
            for method in ['mean','median']:
                for comp in ['B','CR','C','R']:
                    z=method+'_'+comp
                    if not row[z]:continue
                    target=('B'if comp=='CR'else comp)+'_'+f['mask']+'_W'
                    self.assertAlmostEqual(float(f[z])-float(r[target]),float(row[z]),places=7)
        self.assertFalse(any(remaining.values()))
        old,_=expected_folds(stream('revision/orfeo/routes/legacy_windows.csv'))
        self.assertEqual(len(old),293)
        planned,refusals=expected_folds(om.values())
        actual={fold_id(r):(frozenset(x['window_id']for x in members[r['train_set']]),
                            frozenset(x['window_id']for x in members[r['test_set']])) for r in fits.values()}
        self.assertEqual(len(actual),len(fits))
        self.assertEqual(actual.keys(),planned.keys())
        for k,v in planned.items():
            self.assertEqual(actual[k],v,k)
        self.assertEqual(refusals,{fold_id(r)for r in stream('orfeo/drift_refusals.csv')})
if __name__=='__main__':unittest.main()
