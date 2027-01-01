"""Read-only checks for the original 23 CLI cases. Optional --probe uses a temporary copy.
Usage: python -I -S -B -X utf8 cli_check.py PATH_TO_UNPACKED_STAGE [--probe]
Use --probe only with a trusted, hash-verified original. It runs the included judge scripts
in a private disposable copy and requires about 1 GiB free space. Exit code 0 means the
diagnostic completed. Consult false_acceptance for the result, not the process exit alone.
"""
import sys,hashlib,json,tempfile,shutil,subprocess,re
from pathlib import Path
def read(f):return json.loads(f.read_bytes())
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def require(cond,err):
    if not cond:raise ValueError(err)
def validate(d):
    prefix='ROOT/JointPower/step2/revision_1_1'
    errbase=read(d/'logs/query_cli_0.json')['command'][9].rsplit('/',1)[0]
    require(re.fullmatch(prefix+'/local/core_[0-9]+',errbase),'unexpected directory prefix')
    start='2027-01-01T00:00:00+08:00'
    records={r['id']:r for r in read(d/'audit/core/trace_cases.json')}
    base=['query','--config','C','--out',prefix+'/results/C/compat750','--start',start]
    simulate=['simulate','--config','C','--out',errbase+'/err','--hours']
    checks={}
    for i,filename in enumerate(('training.json','inference.csv.gz','training.csv.gz','deployments.json.gz','weather.csv.gz','binding.json','summary.json','segments.csv.gz','binding_ledger.csv','input.json','selection.json.gz','effective.json','blocks/259200.json.gz','checkpoints/259200.json','static.json','seal.json','quarter.csv','complete.json')):
        why='no final receipt' if i==17 else ('missing or foreign ' if i==9 else 'integrity ')+filename
        checks['query_cli_'+str(i)]=(base[:4]+[errbase+'/bad'+str(i)]+base[5:],1,why)
    options=[(base+['--seconds','0'],1,'seconds: positive integer'),(base+['--run','high'],1,'requested run mismatch'),(['resolve','--config','C','--hours','1'],2,'unrecognized arguments'),(simulate+['0'],1,'hours: positive integer'),(simulate+['1','--hours','2'],2,'duplicate flag')]
    for i,t in enumerate(options):checks['option_cli_'+str(i)]=t
    require(set(checks)=={k for k in records if '_cli_' in k},'CLI ID set')
    h=digest(d/'run.py')
    observed={}
    for name,(args,code,reason) in checks.items():
        v=read(d/'logs'/(name+'.json'));a=records[name]
        require(v['command']==['python','-B','-X','utf8',prefix+'/run.py']+args,name+' arguments')
        require(v['script_sha256']==h and v['cwd']==prefix,name+' version')
        require(code==v['exit']==a['exit'] and reason in v['stderr']==a['actual'] and reason==a['expected'],name+' reason')
        observed[name]=dict(exit=code,reason=reason)
    return observed
def call(root,script,*args):
    proc=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','tests/'+script+'.py',*args],cwd=root,capture_output=True,text=True,encoding='utf8')
    return dict(script=script,options=list(args),returncode=proc.returncode,stdout=proc.stdout[-240:],stderr=proc.stderr[-210:].replace(str(root),"COPY"))
def probe(root):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)/'copy'
        shutil.copytree(root,d,ignore=shutil.ignore_patterns('local','.git','__pycache__','*.zip.0*'))
        healthy=call(d,'judge')
        require(healthy['returncode']==0,str(healthy))
        f=d/'logs/option_cli_0.json'
        z=read(f)
        z['command'][-1]='1'
        f.write_bytes(json.dumps(z,ensure_ascii=False,indent=1).encode())
        try:validate(d)
        except ValueError as ex:independent=str(ex)
        else:raise ValueError('new command should fail the independent check')
        stale=call(d,'judge')
        # Only generated rollups are absent in the prepublication simulation.
        # Keep original plans, scripts, raw measurements, process outcomes and
        # all other evidence untouched. This is not a test of the outer ZIP.
        derived=['audit/evd11/check.json','audit/tests.json','acceptance_matrix.csv','acceptance.json','audit/case_mapping.csv','audit/observations.csv']
        for relative in derived:(d/relative).unlink()
        runs=[]
        for cmd in [('corecheck',),('evd_check11','--record'),('judge','--record'),('judge',)]:
            runs.append(call(d,*cmd))
            if runs[-1]['returncode']:break
        return dict(pristine=healthy,change='option_cli_0: --seconds 0 to --seconds 1; retained error output and exit 1',
          independent_rejection=independent,existing_receipt_check=stale,before_aggregation_remove_only=derived,runs=runs,
          false_acceptance=len(runs)==4 and all(x['returncode']==0 for x in runs))
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    summary={'original_cli':validate(root)}
    if '--probe' in sys.argv:summary['experiment']=probe(root)
    print(json.dumps(summary,indent=2,ensure_ascii=False))
