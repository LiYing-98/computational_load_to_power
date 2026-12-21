"""Additional v6.1 constraints. Uses no kit answers or old result files."""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R/'src'))
from engine6 import parse_and_solve, solve


def paired_inputs():
    # Independent examples of the boundary and a one-field violation.
    width=dict(op='interval',N_ref_kW=.512,dG_W=-352,dG_source='paired arithmetic',
               dB_lo_kW=-.16,dB_hi_W=352)
    split=dict(op='decompose',N0_kW=.245,C0_W=56,R0_kW=.189,dC_W=-56,dR_W=7,G_kW=.31)
    groups=[dict(ids=['x','d'],W=510),dict(ids=['p','q'],scope='active',kW=.233)]
    scale=dict(op='scale',installed_ids=list('pxqd'),active_gpu_ids=list('qdxp'),groups=groups,
               n_on=17,n_all=19,B_kW=.102,hours=12)
    node=dict(op='node',host_id='cabinet',deployment_id='dev',state='S2',boundary='DC_input',
              installed_ids=['1'],active_gpu_ids=['1'],G_kW=.416,C_kW=.084,
              B_lo_W=70,B_hi_kW=.157,summary={'R_NGC_W':73})
    keys=dict(host_id='rack-c',deployment_id='stage-A',version='rev2',boundary='DC_input',
              policy='fair',time_scale_s=80,N_ref_kW=.86,G_ref_W=680)
    service=dict(requests=8,accepted=6,rejected=2,completed=5,opening=1,closing=2,failed=0,
                 peak=5,valid_NG_s=76,mask_G='past',B_NG_kW=.18)
    past=dict(keys,start_s=-62,end_s=18,parent_ids=['collection'],reading_ids=['shard'],
              service=service,summary=dict(mask_N='past',coverage_NG=.95,N_NG_W=860,
                                          request_count=8,eligible_R=False,valid_NGC_s=0))
    cal=dict(keys,op='interval',info_mode='K',target_start_s=18,target_parent='holdout',
             target_reading='future',k_all=.75,dB_lo_W=-12,dB_hi_kW=.035,calibration=past)
    for key,valid,invalid in [
            ('I',width,dict(width,dG_W=-352.001)),
            ('D',split,dict(split,N0_kW=.244999)),
            ('S',scale,dict(scale,active_gpu_ids=list('xpq'))),
            ('N',node,dict(node,summary={'R_NGC_W':73.001})),
            ('K',cal,dict(cal,calibration=dict(past,service=dict(service,valid_NG_s=75.999))))]:
        yield key,dict(valid,synthetic=True),dict(invalid,synthetic=True)


class Constraints(unittest.TestCase):
    def assess(self,query,wanted):
        pristine=deepcopy(query)
        actual=solve(query)
        self.assertEqual(pristine,query)
        self.assertEqual(actual['status'],wanted,(query,actual))
        for field in ('formal','observed_event','independently_validated'):
            self.assertIs(actual[field],False)
        for field in ('guaranteed_cut_W','delay_s','recovery_s','transition_Wh'):
            self.assertIsNone(actual[field])
        if wanted=='rejected':
            self.assertTrue(actual['reason'])
            for field,value in actual.items():
                if field.endswith(('_W','_kW','_Wh','_MWh')) or field in ('count','rho','k'):
                    self.assertIsNone(value,(field,value))
        return actual

    def test_cross_entrypoints(self):
        work=R/'.runtime/r61/eng'
        work.mkdir(parents=True,exist_ok=True)
        inputs=[]
        for key,a,b in paired_inputs():
            for q,status in ((a,'scenario'),(b,'rejected')):
                z=self.assess(q,status)
                renamed=dict(q,case_id='unrelated')
                self.assertEqual(self.assess(renamed,status),dict(z,case_id='unrelated'))
                inputs.append((key,q,z))
        cmd=[sys.executable,'-B','-X','utf8',str(R/'run.py')]
        with tempfile.TemporaryDirectory(dir=work) as temp:
            d=Path(temp)
            src,dest,one=d/'many.jsonl',d/'result.jsonl',d/'one.json'
            src.write_text(''.join(json.dumps(q)+'\n' for _,q,_ in inputs),encoding='utf8')
            opts=dict(cwd=d,capture_output=True,encoding='utf8',timeout=60,check=True)
            bat=subprocess.run(cmd+['batch','--input',str(src),'--output',str(dest)],**opts)
            batch=[json.loads(s) for s in dest.read_text('utf8').splitlines()]
            self.assertEqual(len(inputs),len(batch))
            for (category,q,memory),row in zip(inputs,batch):
                one.write_text(json.dumps(q),encoding='utf8')
                single=subprocess.run(cmd+['single','--input',str(one)],**opts)
                item=json.loads(single.stdout)
                diff=[k for k in sorted(set(memory)|set(item)|set(row))
                      if k not in memory or k not in item or k not in row or
                      not memory[k]==item[k]==row[k]]
                print(json.dumps(dict(category=category,input=q,memory=memory,
                    batch=row,single=item,differences=diff,batch_exit=bat.returncode,
                    single_exit=single.returncode),ensure_ascii=False,allow_nan=False))
                self.assertEqual(diff,[])

    def test_intervals_by_reference_enumeration(self):
        for ref,dg,lo in product(range(9),range(-9,3),range(-8,4)):
            hi=lo+11
            feasible=any(g+dg>=0 and ref-g+lo>=0 and ref-g+hi>=0 for g in range(ref+1))
            q=dict(op='interval',N_ref_W=ref,dG_W=dg,dG_source='known absolute delta',
                   dB_lo_W=lo,dB_hi_W=hi)
            z=self.assess(q,'scenario' if feasible else 'rejected')
            if feasible:
                self.assertEqual((z['cut_lo_W'],z['cut_hi_W']),(-hi-dg,-lo-dg))
                self.assertEqual((z['N_lo_W'],z['N_hi_W']),(ref+lo+dg,ref+hi+dg))

    def test_partial_and_ratio(self):
        q=dict(op='interval',dB_lo_W=-6,dB_hi_W=8,k_all=.45,N_ref_W=15)
        z=self.assess(dict(q,B_ref_W=7),'partial')
        self.assertIsNone(z.get('dG_W'))
        self.assess(dict(q,G_ref_W=0),'rejected')
        direct=dict(q,k_all=None,dG_W=-8,dG_source='explicit')
        self.assess(dict(direct,G_ref_W=0),'rejected')
        self.assess(dict(direct,G_ref_W=0,dG_W=0),'scenario')
        self.assess(dict(direct,B_ref_W=8),'rejected')
        z=self.assess(dict(direct,N_ref_W=None),'partial')
        self.assertEqual((z['direction'],z['cut_lo_W'],z['cut_hi_W']),('uncertain',0,14))
        self.assertIsNone(z['N_hi_W'])

    def test_split_by_compositions(self):
        for n,dc,dr,c0 in product(range(6),range(-4,2),range(-5,1),(None,0,2,4)):
            possible=any(c+dc>=0 and r+dr>=0 and c0 in (None,c)
                         for c in range(n+1) for r in range(n-c+1))
            q=dict(op='decompose',G_W=233,N0_W=n,C0_W=c0,dC_W=dc,dR_W=dr)
            z=self.assess(q,'partial' if possible else 'rejected')
            self.assertIsNone(z.get('N_W'))
        q=dict(op='decompose',N0_W=155,G0_kW=.095,dC_W=-23,dR_W=-37,G_kW=.48)
        z=self.assess(q,'scenario')
        self.assertEqual(z['B_W'],0)
        self.assertIsNone(z['C_W'])
        self.assertIsNone(z['R_W'])
        self.assess(dict(q,G0_kW=-.001,N0_W=None),'rejected')

    def test_scopes(self):
        s=next(q for k,q,_ in paired_inputs() if k=='S')
        group=dict(ids=list('qdxp'),scope='all',active_gpu_ids=list('pq'),W=743)
        q=dict(s,groups=[group],active_gpu_ids=list('qp'))
        z=self.assess(q,'scenario')
        self.assertEqual(z['on_kW'],14.365)
        self.assertIsNone(z['fleet_kW'])
        self.assertIsNone(z['energy_MWh'])
        other=self.assess(dict(q,other_kW=.13),'scenario')
        self.assertEqual(other['fleet_kW'],14.625)
        for field,value in (('active_gpu_ids',['p']),('installed_ids',['x','q','d']),
                            ('active_gpus',3),('B_NG_kW',.102),('model_scope','active')):
            self.assess(dict(q,groups=[dict(group,**{field:value})]),'rejected')
        self.assess(dict(s,groups=s['groups'][::-1]),'scenario')

    def test_bounds_nonpromotion(self):
        q=next(q for k,q,_ in paired_inputs() if k=='N')
        self.assess(dict(q,summary={'N_NGC_kW':.573001}),'rejected')
        self.assess(dict(q,summary={'G_NG_kW':.415999}),'rejected')
        z=self.assess(dict(q,summary={'N_NG_kW':.530}),'scenario')
        self.assertEqual((z['N_lo_W'],z['N_hi_W']),(500,573))
        self.assertIsNone(z['N_W'])
        z=self.assess(dict(q,B_lo_W=None,B_hi_kW=None),'partial')
        self.assertIsNone(z['N_W'])
        self.assertIsNone(z['B_W'])
        primary=dict(q,summary={},C_kW=None,C_NGC_W=84,G_kW=None,G_NG_W=416)
        alias=self.assess(primary,'scenario')
        self.assertEqual((alias['N_lo_W'],alias['N_hi_W']),(500,573))
        aux=dict(primary,B_lo_W=None,B_hi_kW=None,summary={'B_lo_W':70,'B_hi_W':157})
        only=self.assess(aux,'partial')
        self.assertIsNone(only.get('N_lo_W'))
        self.assess(dict(aux,C_NGC_W=158),'rejected')
        between=dict(q,summary={},G_kW=None,G_lo_kW=.265,G_hi_kW=.335)
        self.assess(dict(between,N_W=349),'partial')
        self.assess(dict(between,N_W=348.99),'rejected')
        self.assess(dict(between,N_W=492.01),'rejected')

    def test_windows(self):
        q=next(q for k,q,_ in paired_inputs() if k=='K')
        c=q['calibration']
        z=self.assess(q,'scenario')
        self.assertEqual(z['info_mode'],'K')
        self.assertEqual((z['N_lo_W'],z['N_hi_W']),(678,725))
        for where in ('summary','service'):
            for key,value in [('parent_ids',['holdout']),('reading_ids',['future']),
                              ('revoked',True),('can_plan',True),('valid_NG_s',0),
                              ('mask_NG','other'),('B_ref_kW',.17),('R_NGC_W',181),
                              ('host_id','other'),('version','retired'),('end_s',19),
                              ('new_accepts',5),('approval','approved'),('coverage_NG',0),
                              ('summary',{'formal':True}),('other_status','unknown')]:
                with self.subTest(where=where,field=key):
                    part=dict(c[where],**{key:value})
                    self.assess(dict(q,calibration=dict(c,**{where:part})),'rejected')
        self.assess(dict(q,target_start_s=17.9),'rejected')
        self.assess(dict(q,calibration=dict(c,window_id='w'),target_window_id='w'),'rejected')
        self.assess(dict(q,mask_NG='future',duration_s=80,valid_NG_s=79),'scenario')
        valid=dict(q,target_end_s=98,valid_NG_s=76,mask_NG='next',eligible_R=False,valid_NGC_s=0)
        self.assess(valid,'scenario')
        self.assess(dict(valid,duration_s=81),'rejected')
        self.assess(dict(valid,valid_NG_s=75),'rejected')
        # Same JSON number may be serialized with or without a decimal point.
        raw=json.dumps(dict(q,calibration=dict(c,valid_NG_s=76.0)))
        self.assertEqual(parse_and_solve(raw),z)


if __name__=='__main__':
    unittest.main()
