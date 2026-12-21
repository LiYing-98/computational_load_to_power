"""Public regression tests, independent synthetic clocks. No grants or hardware."""
import sys, unittest, math, json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common5 import out, read
from orfeo_mask5 import align, roll, gate
from orfeo_maskaudit5 import DEST, raw_support


def track(value, stop=60, start=0):
    t = np.arange(start,stop+1,dtype=float)
    return t,np.full(len(t),value,dtype=float)


def fixture():
    return {k:track(v) for k,v in zip(['N','G','C0','C1','Sum'],[800,300,90,110,200])}


class MaskTest(unittest.TestCase):
    def test_synthetic(self):
        report=[]
        def run(label,changes,inputs,expected,reason,**kw):
            d=fixture()
            for key,v in inputs.items():
                if v is None:
                    d.pop(key)
                else:
                    d[key]=v
            try:
                q=roll(align({k:d[k] for k in ['N','G']},**{'stop':60,**kw})).iloc[0]
                v=roll(align(d,**{'stop':60,**kw})).iloc[0]
                a=[q.sec,v.sec,v.check_sum_s,q.B,v.B,v.R,v.closure_W,bool(gate(v.sec,60))]
                actual=[float(x) if math.isfinite(x) else None for x in a[:-1]]+[a[-1]]
            except ValueError as e:
                actual=str(e)
            if isinstance(expected,str):
                self.assertEqual(actual,expected)
            else:
                for y,x in zip(actual,expected):
                    if x is None:
                        self.assertIsNone(y,label)
                    else:
                        self.assertAlmostEqual(x,y,places=7,msg=label)
            report.append(dict(case=label,fixture_overrides=changes,expected=json.dumps(expected),
                     actual=json.dumps(actual),reason=reason,status='pass'))
        correct=[60,60,60,500,500,300,0,True]
        absent=[60,60,0,500,500,300,None,True]
        run('full','none',{},correct,'闭合与两主窗各 60 秒')
        run('sum55','Sum 0..55',{'Sum':track(200,55)},[60,60,55,500,500,300,0,True],'校验只剩 55 秒')
        run('sum0','Sum omitted',{'Sum':None},absent,'缺汇总时保留 B、R')
        run('sum_nan','Sum entirely NaN',{'Sum':track(float('nan'))},absent,'无有效校验不能声称闭合')
        run('sum_slow','Sum at 3 s',{'Sum':(np.arange(0,61,3),np.full(21,200))},absent,'时标稀疏，仅校验缺失')
        run('sum_duplicate','duplicate Sum',{'Sum':([0,0,1],[200]*3)},absent,'拒绝重复的校验通道')
        run('sum_offset','Sum 192 W',{'Sum':track(192)},[60,60,60,500,500,300,8,True],'只报告闭合差')
        run('cpu55','C1 0..55',{'C1':track(110,55)},[60,55,55,500,500,300,0,False],'NG 不受缺封装影响')
        run('cpu_missing','C1 omitted',{'C1':None},[60,0,0,500,None,None,None,False],'R 无值，绝不置零')
        run('gate95','C1 0..57',{'C1':track(110,57)},[60,57,57,500,500,300,0,True],'95% 闭门')
        run('async','C0 +0.25 s',{},[60,59.75,59.75,500,500,300,0,True],'按有效交集积分',shift={'C0':.25})
        t=np.r_[0:20,30:61]
        run('gap','C1 gap (19,30)',{'C1':(t,np.full(len(t),110))},[60,49,49,500,500,300,0,False],'不跨长断点')
        run('negative','N=265',{'N':track(265)},[60,60,60,-35,-35,-235,0,True],'保留负差以待审计')
        run('duplicate','duplicate G',{'G':([0,0,1],[300]*3)},'invalid or duplicate timestamps: G','主通道重复拒绝')
        run('cross_day','86401 s',{},'window must stay within one UTC day','跨日实验拒绝',stop=86401)
        run('noon','split t=30 s',{},[59,59,59,500,500,300,0,True],'跨分区插值段不可用',split=30)
        out(DEST/'synthetic.csv',report)
    def test_partial_and_support(self):
        # A time-varying package makes a wrong closure denominator visible.
        cpu=fixture()
        cpu['C1']=(np.arange(61),110+np.arange(61))
        cpu['Sum']=(np.arange(56),200+np.arange(56))
        for alternate in ({},{'P0':track(790)}):
            x=roll(align(dict(cpu,**alternate),stop=60)).iloc[0]
            self.assertEqual((x.C,x.R,x.check_sum_s,x.C_check_W,x.Sum_check_W,x.closure_W),
                             (230.,270.,55.,227.5,227.5,0.))
        # Two staggered tracks, linear on the support. Ignore Sum in both.
        d={'N':(np.arange(121),800+np.arange(121)),
           'G':(np.arange(120)+.5,np.full(120,300))}
        for split in (None,60):
            a=align(d,120,split=split)
            b=roll(a,60)
            support=[raw_support(d,a,np.array(keep),60) for keep in ([True,False],[False,True])]
            for k in d:
                self.assertEqual(len(np.intersect1d(support[0][k],support[1][k]))>0,split is None)
            if split is None:
                self.assertAlmostEqual(b.B[0],530.25)
                self.assertAlmostEqual(b.B[1],589.75)
                self.assertAlmostEqual(roll(a,60,5).sec.sum(),100)
            else:
                self.assertAlmostEqual(b.sec.sum(),117.5)
    def test_source_window_pairs(self):
        # Cross-check the published tables without the original cache.
        byid={r['window_id']:r for r in read('orfeo/windows.csv') if r['source_id']=='O5N'}
        compare=read(DEST/'comparison.csv')
        self.assertEqual(set(byid),{r['window_id'] for r in compare})
        self.assertEqual(len(byid),len(compare))
        for r in compare:
            w=byid[r['window_id']]
            c=float(w['check_sum_s'])
            self.assertLessEqual(c,float(w['valid_NGC_s'])+1e-7)
            self.assertAlmostEqual(c,float(r['old_valid_NGC_s']),places=7)
            if c:
                self.assertAlmostEqual(float(w['C_check_W'])-float(w['Sum_check_W']),float(w['closure_W']),places=6)
            else:
                self.assertFalse(w['closure_W'])
            self.assertNotIn('-Sum',w['channel_ids'])
            for m,cols in (('NG','NGB'),('NGC','NGCBR')):
                s=float(w['valid_'+m+'_s'])
                self.assertAlmostEqual(s,float(r['new_valid_'+m+'_s']),places=7)
                self.assertEqual(w['pass95_'+m],str(s+1e-10>=.95*int(w['duration_s'])))
                if not s:
                    self.assertFalse(w['B_'+m+'_W'])
                    continue
                p={k:float(w[k+'_'+m+'_W']) for k in cols}
                self.assertAlmostEqual(p['N']-p['G'],p['B'],places=6)
                if m=='NGC':
                    self.assertAlmostEqual(p['B']-p['C'],p['R'],places=6)
        for row in read(DEST/'noon_support.csv'):
            if row['method']=='split_raw':
                self.assertEqual((row['shared_raw_n'],row['train_outside'],row['test_outside']),('0','0','0'))


if __name__=='__main__':
    unittest.main()
