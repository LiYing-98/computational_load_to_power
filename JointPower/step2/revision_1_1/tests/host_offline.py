"""Independent read-only controls on J03–J06, host, stress and inference evidence. Python 3.12, no weights."""
from pathlib import Path
import hashlib,math,json,sys,gzip,collections,itertools,subprocess
if not __debug__:raise RuntimeError('Do not disable assertions')
N=Path(__file__).resolve().parents[1]
D=N/'audit/host'
def read(path):
    if path.suffix=='.gz':return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_bytes())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def close(a,b):return math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-9)
def main():
    raw=read(D/'check.json')
    cases=raw['cases']
    def index():
        assert cases and len({x['id'] for x in cases})==len(cases)==raw['tests']
        assert sum(x['negative'] for x in cases)==raw['negatives']
        assert dict(collections.Counter(x['criterion'] for x in cases))==raw['counts']
        assert all(x['command'] and x['status']=='PASS' and x['layer'] and x['criterion'] and 'actual' in x and 'expected' in x for x in cases)
        assert all(x.get('error') and x['actual'] and (x['error'] in str(x['actual']) or x['layer']=='offline independent')
                   for x in cases if x['negative'])
        assert raw['input_hashes'] and all(sha(N/k)==v for k,v in raw['input_hashes'].items())
        return {x['id']:x for x in cases}
    q=index()
    for key in ('choices','panels'):
        folder=N/'audit/choices' if key=='choices' else D/'panels'
        v=read(folder/'check.json')
        assert v==raw['summary'][key] and v['status']=='PASS'
        script=N/'tests'/('host_'+key+'_check.py')
        z=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(script),'--out',str(folder)],cwd=N,check=True,capture_output=True)
        assert json.loads(z.stdout)==v
    forms={}
    for k,r in q.items():
        if k.startswith('H4.'):
            a,b=k.rsplit('.',1)
            forms.setdefault(a,set()).add(b)
    assert forms and all(x=={'base','change','omit','invalid'} for x in forms.values())
    for k in forms:assert q[k+'.invalid']['negative'] and not q[k+'.base']['negative']
    paths=read(D/'profile_paths.json')
    assert sum(map(len,paths.values()))==72
    for label,keys in paths.items():
        for z in keys:
            f,member=z.split('#')
            _,profile,_,column=member.split('.')
            cell=q['cell.'+f[0]+'.'+profile+'.'+column]
            assert cell['source']['column']==column==label
            assert cell['source']['paper_row_id']==profile
            assert cell['expected']==cell['actual']==read(N/'configs'/f)['profiles'][profile]['features'][column]
        for tag in ('base','change'):
            row=q['H4.profiles.features.'+label+'.'+tag]
            assert row['actual']['value']==row['expected']
            exp=row['actual']['expert']
            assert exp['L'] in row['actual']['projection'] or exp['B'] in row['actual']['projection']
            assert exp['rho']==.5 and exp['target']=='G-perGPU' and exp['policy_version']=='raw_ratio_v2'
            assert close(exp['used_W'],sum(min(c['limit_W'],exp['precap_W']/len(exp['card_meter'])) for c in exp['card_meter']))
    combinations=read(D/'combinations.json.gz')
    for c,expected in dict(A=30,B=30,C=15,D=15).items():
        rr=combinations[c]
        pairs={(x['L'],x['B']) for x in rr}
        assert len(rr)==len(pairs)==36 and sum(x['static_ready'] for x in rr)==expected
        assert all(x['required'] and x['weights_ready'] and (x['static_ready'] or x['missing'] or x['issues']) for x in rr)
        for l,b in pairs:
            for rho in ('0','0.05','0.501','0.9999999999999999','1'):
                r=q['model.'+l+'.'+b+'.'+rho]['actual']
                assert r['available'] and not r['missing'] and r['receipt']['rho']==float(rho)
                assert r['receipt']['L']==l and r['receipt']['B']==b
            for rho in ('-0.01','1.0001'):assert q['bounds.'+l+'+'+b+'@'+rho]['negative']
    for tag in ('base','common','single','reopen'):
        samples=q['concurrency.'+tag]['actual']
        assert {v['group'] for v in samples}=={'Mixed','Live','Batch'}
        for v in samples:
            changed=tag=='common' or tag=='single' and v['group']=='Mixed'
            assert v['source']['original']==128 and v['source']['effective']==(64 if changed else 128)
            assert v['source']['effective']/2==v['derived']['effective']
            assert abs(v['receipt']['k_raw']-(.9599279754299829 if changed else .9606496369963422))<1e-10
    for name in ('auto','explicit','alias'):
        r=q['qwen.'+name]['actual']
        assert r['precision']=='bfloat16' and r['model']['adopt_benchmark'] and r['ready']
        assert r['prediction']['L']=='L1' and r['prediction']['B']=='B3'
    assert q['qwen.conflict']['negative']
    for key,value in [('model_id','Qwen/Qwen3-8B'),('config_revision','b968826d9c46dd6066d109eabc6255188de91218')]:
        test=q['joint.'+key+'.change']
        a=test['actual']
        assert not test['negative'] and test['expected']==value==a['receipt'][key] and a['ready']
        assert (a['layers'],a['params_B'],a['precision'])==(36,8,'bfloat16')
        assert q['H4.profiles.context.model_profile.'+key+'.change']['negative']
    for tag,delta in dict(omit=1950.7298784171035,null=1950.7298784171035,explicit=1950.7298784171035,lower=-1300).items():
        r=q['cap.'+tag]['actual']
        assert close(r['delta_W'],delta)
        assert r['rates']['limit_origin']==dict(omit='omitted',null='null',explicit='explicit',lower='explicit')[tag]
        assert r['rates']['limit_W']==(650 if tag=='lower' else 1000)
        if tag=='lower':assert r['sample']['infer_capped_s']+r['sample']['train_capped_s']==13*900
    source=read(D/'panels/training.json.gz')['registry']
    top=max(int(x['cards']) for x in source['source_gpu'] if x['tier']=='B0' or x['business']=='B0')
    assert top==64
    for level,value in [('low',.9),('high',1.1)]:
        for n in (63,64,65,128,1024):
            r=q['tier.'+level+'.'+str(n)]['actual']
            w=r['card_W']*1000/700*(value if n>top else 1)
            assert r['N']==n and close(r['scenario_pre_W'],w) and close(r['scenario_W'],min(750,w))
            assert (r['method']=='above')==(n>top)
    for gp,cp in itertools.product(('ratio','keep'),repeat=2):
        r=q['migration.'+gp+'.'+cp]['actual']['training']
        assert close(r['precap_W'],r['card_W']*(900/700 if gp=='ratio' else 1))
        assert close(r['Cp_W'],float(next(x['value'] for x in source['source_cpu'] if x['model']=='C0'))*(600/720 if cp=='ratio' else 1))
    assert close(q['changed.R']['actual']['train_R_W'],200) and close(q['changed.R']['actual']['infer_R_W'],200)
    for st in ('bare','inactive','standby','idle','off'):
        r=q['isolate.'+st]['actual']
        assert close(r['event_W']*900,r['state_W']*r['occupied_s'])
    for key,expected in [('multi_cpu_explicit',240),('multi_cpu_unknown',None)]:
        z=read(D/(key+'.json.gz'))['reply']
        assert z['segments'][0]['hosts'][0]['C_W']==expected
        assert (z['summary']['server_kWh'] is None)==(expected is None)
    print(json.dumps(dict(status='PASS',counts=raw['counts'],cases=len(q),four_mode=len(forms),negative=raw['negatives'],receipt=sha(D/'check.json'))))
if __name__=='__main__':main()
