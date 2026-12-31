"""Explicit compatibility rules for old observations that are affected by new execution identities."""
from semantic import *
def check_other(i,t,v,ref):
    if '/effects.' in i and 'run_id' in ref:
        d=N/'results'/ref['case']/ref['track'];ref['run_id']=read(d/'complete.json')['run_id']
    elif '/biz.' in i and t['negative'] and 'deployment_dtype.' in i and i.endswith('.invalid'):
        field=i.split('deployment_dtype.')[-1].rsplit('.',1)[0]
        need(type(v) is str and ('profiles.P0010.context.deployment_dtype.'+field+'=True:') in v and ('expected' in v or 'valid' in v or 'unsupported' in v),i+' wrong dtype rejection');return
    need(exact(v,ref),i+' unexpected semantic difference')

