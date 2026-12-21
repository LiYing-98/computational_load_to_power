"""Complete, isolated fixtures only. Never read by lookup, replay of data or scoring."""
from copy import deepcopy
from lookup import fixed,job_for,normalize
from admission5 import fingerprint,bundle

def query(mode='P',target='B0',key=None):
    key=key or 'T001_'+mode+'_'+target
    q=job_for(fixed()[key])
    q.update(version='v1',source_id='lab',family_id='lab_family')
    if target[1:]!='0':
        q.update(deployment_id='dep1',model='lab_model',active_gpus=1,TP=1,precision='BF16',engine_version='engine-v1',service_mode='online')
    if '2' in target:
        q.update(to_req_s=8,input_tokens_plan=128,output_tokens_plan=64)
        if target.endswith('22'):q['from_req_s']=4
    if mode=='K':
        q.update(host_id='U',target_parent='test',target_reading='late',target_start=10,time_scale_s=60,calibration_ref='cal0')
    return normalize(q)

def record(q,route=None,value=37,ident='x'):
    r={k:v for k,v in q.items() if k not in ('gpu_or_platform','count','target','use_mode','hours','allow_scenario')}
    c=q['target'].lstrip('d')[0]
    r.update(record_id=ident,component=c,route=route or ('direct' if c=='B' else 'residual'),gpu_sku=q['gpu_or_platform'],
             host_id=q.get('host_id','U'),value_W=value,verified_NG=True,verified_C=route=='split' or c=='R',
             provenance='derived',evidence_id='win'+ident)
    if q['use_mode']=='P':r.update(transfer_basis='test'+ident)
    return r

def event(r,scope,rev=1,status='approved'):
    return dict(record_id=r['record_id'],revision=rev,scope=scope,status=status,reviewer='independent_mock',fingerprint=fingerprint(r))

def sign(reg,r,scope):
    r['proof_hash']=fingerprint(bundle(r,reg,scope))
    return event(r,scope)

def fixture(q,rows=None):
    scope='planning' if q['use_mode']=='P' else 'local'
    rows=rows if rows is not None else [record(q)]
    reg=dict(records=rows,events=[],evidence=[],checks=[],sources=[])
    for r in rows:
        reg['sources'].append(dict(source_id=r['source_id'],version=r['version'],family_id=r['family_id'],locator='isolated lab archive #1'))
        obs=deepcopy(r)
        proof=dict(scope=scope,host_id=r['host_id'],target_id=r['target_id'],evidence_id=r['evidence_id'])
        if scope=='planning':
            proof.update(held_host='held',validation_key='unseen-host/001',transfer_basis=r['transfer_basis'])
        else:
            proof.update(start=0,end=6,policy=r['policy'],time_scale_s=r['time_scale_s'],deployment_id=r.get('deployment_id'),calibration_ref=r['calibration_ref'],reading_ids=['a','b'],parent_ids=['early'])
        for end,i in [('from',0),('to',1)]:
            if not r.get(end+'_state'):continue
            b=(40 if r.get('from_state') else 0)+(r['value_W'] if i else 0)+(20 if r['component']=='R' else 0)
            obs[end]=dict(state=r[end+'_state'],host_id=r['host_id'],reading_id='ab'[i],parent_id='early',start=3*i,end=3*i+2,
                          deployment_id=r.get('deployment_id') if r[end+'_state']!='S0' else None,level=r.get(end+'_req_s',r.get(end+'_batch',r.get('batch'))),
                          mask_N='m',mask_G='m',N_W=b+50,G_W=50,installed_measured=r['installed_gpus'],all_feeds=True)
            # Signed endpoint summaries for a two-second synthetic interval.
            w=obs[end];state=w['state']
            live=state!='S0';active=state=='S2'
            w.update(raw_locator='archive #1/'+r['evidence_id']+'/'+w['reading_id'],
                     use_mode=q['use_mode'],duration_s=2,mask_NG='m',valid_NG_s=2,coverage_NG=1,
                     eligible_B=True,B_W=b,engine_loaded=live,resident=live,warmed=live,
                     ready=live,queue_empty=True,in_flight=0,waiting=0,decoding=0,
                     arrivals=int(active),completed=int(active),background_clean=True,
                     stable=True,events_complete=True,overlaps_call=active)
            if r['verified_C']:
                w.update(mask_C='m',C_W=20,packages=r['sockets'],R_W=b-20,mask_NGC='m',
                         valid_NGC_s=2,coverage_NGC=1,eligible_R=True)
        reg['evidence'].append(obs);reg['checks'].append(proof)
        reg['events'].append(sign(reg,r,scope))
    return reg
