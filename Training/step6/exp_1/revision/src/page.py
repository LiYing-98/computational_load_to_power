"""Build a standalone offline tool from the pinned component registries, not the test cases."""
from base import *
def refs():
    cpus={r['business']:r for r in rows(F/'Training/step5/revision/registry/applicability.csv')
        if r['model']=='C1'and r['platform']=='Kestrel_EPYC9554x2_H100x4'}
    hist=countmap(rows(at('results/profiles.csv')),'configuration')
    cfg={}
    for r in rows(F/'Training/step4/revision/registry/parameters.csv'):
        if r['tier']!='B1'or r['gpu']!='H100'or r['model_id']!='F'or not r['registry_id'].startswith('S01_'):continue
        biz=r['business'];m=int(r['cards'])//4;key=f'{biz}-{m:02}';n=hist[key]
        assert r['unit']=='W/card'and cpus[biz]['unit']=='W/node'
        # Match the individual frozen components as serialized by S01. Add the two decimal literals without float-rounding their sum.
        a=str(4*float(r['value']));b=str(float(cpus[biz]['value']))
        cfg[key]=dict(label=('扩散'if biz=='SD'else'LoRA')+f'　/　{m} 台 · {m*4} 卡',m=m,g=a,c=b,runs=int(n['runs']),complete=int(n['completed']),q=int(n['job_q']),h=int(n['job_h']))
    assert set(cfg)==set(hist)and len(cfg)==9
    return dict(sorted(cfg.items(),key=lambda a:(a[0][:1]!='S',a[1]['m'])))
def build():
    cfg=refs();lines={s:{'12':[],'54':[]}for s in ['HPE','Delta']}
    for r in rows(B/'config/source_points.csv'):
        h=r['source']=='H665'
        lines['HPE'if h else'Delta'][r['rail_V']].append([r['declared_dc_W']if h else r['observed_dc_W'],str(D(r['eff_pct'])/100)])
    template=(B/'src/decision.html').read_text('utf8')
    text('reports/decision.html',template.replace('__PROFILES__',json.dumps(cfg,ensure_ascii=False)).replace('__CURVES__',json.dumps(lines)))
    write('audit/page_inputs.csv',[dict(profile=k,**r,exact_known_W=D(r['g'])+D(r['c']))for k,r in cfg.items()])
    print('profiles',len(cfg),'supply families',len(lines),'bytes',at('reports/decision.html').stat().st_size)
if __name__=='__main__':build()
