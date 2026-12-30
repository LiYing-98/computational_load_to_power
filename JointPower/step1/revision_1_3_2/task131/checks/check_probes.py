"""Read saved observations only. 1.3 means diagnostic mode and never approves a release."""
import argparse, json, math, re, sys
from pathlib import Path
def unique(pairs):
    if len(dict(pairs))!=len(pairs):raise ValueError('Duplicate JSON key')
    return dict(pairs)
def refuse(x): raise ValueError('Invalid number '+x)
def need(ok,info):
    if not ok:raise ValueError(info)
def near(v,x):
    return type(v) in (int,float) and math.isfinite(v) and math.isclose(v,x,rel_tol=1e-9,abs_tol=1e-6)
def check(doc,revision):
    need(doc['revision']==revision and doc['backend']=='JointPower.step1.revision_'+revision.replace('.','_'),'Wrong revision')
    rows=doc['events']
    keys={k+format(i,'02d') for k,n in [('B',13),('M',10),('T',7),('E',7),('H',12),('I',1)] for i in range(1,n+1)}
    keys.update('X%02d%s'%(i,j) for i in range(1,7) for j in ['v','r'])
    need(set(rows)==keys,'Missing or extra IDs '+str(sorted(set(rows)^keys)))
    rejects=set('B02 B03 B04 B08 B09 B10 B11 M04 T01 T02 T03 T04 E01 E03 E05 H03 H05 H06 H12'.split())
    power={'B01':1.3835992830182808,'B05':1.3368783817391092,'B06':1.3835992830182808,'B12':1.8928972118611493,
           'H01':1.3965446796176517,'H02':1.3965446796176517,'H04':1.4248973026054235,'H07':1.413454348634629,
           'H08':1.4276435346236382,'H09':1.4276435346236382,'H10':1.3965446796176517,'H11':1.3965446796176517}
    lv=['L0','L0A','L1','L2','L3','L4']
    shapes={'M01':(6,6),'M02':(5,6),'M03':(5,6),'M05':(0,0),'M06':(1,2),'M07':(4,5),
            'M08':(4,6),'M09':(5,6),'M10':(5,6),'T05':(5,6),'T06':(5,6),'T07':(5,6),
            'E02':(6,6),'E04':(6,6),'E06':(6,6),'E07':(6,6)}
    def check_one(k,z):
        need(re.fullmatch('[0-9a-f]{64}',z['input_sha256']),'input digest')
        status=z['status']
        if k in rejects:
            need(status=='rejected' and isinstance(z.get('error'),str) and z['error'].strip(),'expected explicit rejection')
            return
        if k.startswith('X') and int(k[1:3])<=4:
            if k.endswith('v') and status=='rejected':
                need('i2' in z['error'],'validate must identify i2')
                return
            need(status=='returned','expected structured allocation diagnostic')
            a=z['result'] if k.endswith('r') else z['result']['response']
            need(a.get('allocation_valid') is False and 'i2' in str(a.get('allocation_issues','')),'missing i2 allocation diagnostic')
            if k.endswith('r'):need(a['instance_metering_ready'] is False,'must be unready')
            return
        need(status=='returned','unexpected '+str(status)+' '+str(z.get('error',''))[:200])
        y=z['result']
        if k in shapes:
            n,m=shapes[k]
            expect={l+'+B'+str(b) for l in lv[:n]for b in range(m)}
            pairs=y['available_pairs']
            need(len(pairs)==len(expect) and set(pairs)==expect,'incorrect eligible pairs')
            need(y['available'] is (k not in ('M03','M05')),'incorrect selected eligibility')
            roots={'M03':['context.model_type'],'M05':['x_hardware_precision_matched_peak_compute_tflops']}.get(k,[])
            need([r['key'] for r in y['missing_inputs']]==roots,'wrong minimal prompt')
            for r in y['missing_inputs']:
                need(all(isinstance(r.get(f),str) and r[f].strip() for f in ('name_zh','unit','reason','alternative','condition')),'incomplete prompt')
            if k=='M05':need(roots[0] in y['missing'],'F14 absent from missing')
        elif k in power:
            need(near(y['summary']['center_kWh'],power[k]) and y['summary']['coverage']==1,'center energy or coverage drift')
            if k.startswith('B'):
                h=y['first_host']
                need(h['B_W']=={'B01':350,'B05':200,'B06':350,'B12':390}[k],'non-GPU value')
                need((h['C_W'],h['R_W'])==((240,150) if k=='B12' else (None,None)),'component misuse')
            if k in ('H02','H08','H10'):
                target={'H02':'H01','H08':'H09','H10':'H11'}[k]
                need(set(y['common'])=={'summary','quarter','hour','training_stats','checkpoint'},'wrong comparison keys')
                need(y['common']==rows[target]['result']['common'],'resume vs full drift')
        elif k in ('B07','B13'):
            need(y['summary']['center_kWh'] is None and y['summary']['server_kWh'] is None and y['summary']['coverage']<1,'must keep partial coverage')
            h=y['first_host']
            need((h['C_W'],h['R_W'],h['B_W'],h['AC_W'])==((200,None,None,None) if k=='B07' else (None,150,None,None)),'invented or lost component')
        elif k.startswith('X'):
            if k.endswith('v'):
                need(y['layout'] is True and y['response'].get('allocation_valid',True) is True,'valid layout rejected')
            else:
                need(y['layout']['physical_layout_valid'] is True and y.get('allocation_valid',True) is True,'valid layout')
                need(y['static_available'] is True and y['physical_limits_known'] is True and y['execution_ratio_valid'] is True,'valid input blocked')
                need(y['instance_metering_ready'] is y['weights_ready'] and type(y['weights_ready']) is bool,'wrong readiness')
        elif k=='I01':
            need(y['pin_unchanged'] is True and y['next_unchanged'] is True,'returned identity leaked into another request')
        else: raise ValueError('unhandled ID')
    errors={}
    for k in sorted(keys):
        try: check_one(k,rows[k])
        except (TypeError,ValueError,KeyError,IndexError,AttributeError,OverflowError) as e:errors[k]=str(e)
    return {'revision':revision,'scope':'targeted_probes_only','tested':len(keys),'met':len(keys)-len(errors),
            'unmet':len(errors),'errors':errors,'pass':not errors and revision=='1.3.1'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file',type=Path)
    p.add_argument('--revision',choices=['1.3','1.3.1'],required=True)
    a=p.parse_args()
    try:
        data=json.loads(a.file.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,parse_constant=refuse)
        d=check(data,a.revision)
    except (OSError,ValueError,KeyError,TypeError,OverflowError) as exc:
        print(json.dumps({'pass':False,'error':str(exc)}))
        sys.exit(2)
    print(json.dumps(d,ensure_ascii=True,indent=2,allow_nan=False))
    sys.exit(0 if d['pass'] or a.revision=='1.3' else 1)

