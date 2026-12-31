"""Regenerate non-annual receipts from the read-only project. Run in a fresh REV copy."""
from runner import *
import argparse
def legacy():
    old=A/'host_before'
    old.mkdir(exist_ok=True,parents=True)
    os.environ['TEMP']=os.environ['TMP']=str(old)
    for path,arg in [('pa_core/stress_replay',O),('pa_host/host_controls',R),('pa_core/profile_entry',R)]:
        key=path.split('/')[1]
        receipt=call('host_old_'+key,K/'prior'/(path+'.py'),arg)
        data=json.loads(receipt['stdout'])
        if key=='host_controls':
            # runner.rel normalizes backslashes, including escaped newlines of the module docstring.
            import ast
            doc=ast.get_docstring(ast.parse((K/'prior'/(path+'.py')).read_bytes()),clean=False)
            assert data['scope']==doc.replace(chr(10),'/n')
            data['scope']=doc
        target=old/(key+'.json')
        if target.exists():
            assert read(target)==data,key
        else:
            save(target,data)
def main(stage):
    if stage in ('legacy','all'):legacy()
    if stage in ('panel','all'):
        if (A/'choices/check.json').exists() or (A/'host/panels/check.json').exists():
            raise ValueError('fresh output under REV/audit required for full panel generation')
        call('host_layers',N/'tests/host_choices.py','--out',A/'choices','--phase','layers')
        call('host_panels',N/'tests/host_panels.py','--out',A/'host/panels','--phase','all')
        call('host_panels_check',N/'tests/host_panels_check.py','--out',A/'host/panels','--write',offline=True)
        call('host_bindings',N/'tests/host_choices.py','--out',A/'choices','--phase','rest')
        call('host_choices_check',N/'tests/host_choices_check.py','--out',A/'choices','--write',offline=True)
    if stage in ('parameters','all'):call('host_parameters',N/'tests/host_parameters.py')
    if stage in ('offline','all'):call('host_offline',N/'tests/host_offline.py',offline=True)
if __name__=='__main__':
    parse=argparse.ArgumentParser()
    parse.add_argument('stage',choices=('legacy','panel','parameters','offline','all'))
    main(parse.parse_args().stage)
