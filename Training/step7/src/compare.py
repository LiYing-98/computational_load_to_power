"""Compare completed computations. Independent results must exist before this script runs."""
from study import *
o=Path(sys.argv[1]);a=o/'audit';r=o/'results'
def unique(v,key):
    by={key(x):x for x in v};assert len(by)==len(v);return by
def checkpairs():
    v=rows(a/'independent_windows.csv')
    suffix=lambda x:(x['run_id'],x['branch'])
    ind=unique(v,lambda x:(*suffix(x),int(x['start_s'])*10**6))
    main=unique(rows(r/'windows.csv'),lambda x:(*suffix(x),int(x['start_us'])))
    assert set(ind)==set(main)
    diff=[]
    for k,x in ind.items():
        y=main[k];assert all(x[j]==y[j]for j in ['configuration','nodes','valid_us'])and x['state']==y['terminal']
        z={m:abs(D(y[m])-D(x[m]))for m in ('observed_G_W','observed_Cp_W','predicted_G_W','predicted_Cp_W')}
        z['error_K_W']=abs(D(y['error_K_W'])-D(x['K_error_W']))
        assert max(z.values())<=D('1e-7')
        diff.append(dict(run_id=k[0],branch=k[1],start_us=k[2],valid_us=int(x['valid_us']),**z))
    save(a/'paired_differences.csv',diff)
    print('matched',len(diff),'max W',max(max(y[j]for y in diff)for j in z))
    metrics=['valid_s','mae_node_W','bias_node_W','mae_group_kW','group_signed_kWh','sum_abs_window_kWh']
    def key(x):return tuple(x[j]for j in ['cohort','configuration','branch','scale_s'])
    scores=unique(rows(a/'independent_scores.csv'),key)
    ref=unique([v for v in rows(r/'scores.csv')if v['scope']=='observed_intersection'],key)
    assert set(ref)=={k for k in scores if k[1]!='ALL'or k[2]=='F+C1'}
    comp=[]
    for k,x in scores.items():
        group=k[1] if k in ref else 'SD' if k[2].startswith(('blocks','matched'))else 'LoRA'
        y=ref[k[0],group,*k[2:]]
        assert (x['windows'],x['jobs'])==(y['windows'],y['jobs'])and D(x['valid_s'])*10**6==round(D(y['valid_s'])*10**6)
        z={j:abs(D(x[j])-D(y[j]))for j in metrics}
        assert max(z.values())<=D('1e-7')
        comp.append(dict(cohort=k[0],ind_group=k[1],main_group=group,branch=k[2],scale_s=k[3],jobs=x['jobs'],windows=x['windows'],**z))
    save(a/'score_differences.csv',comp)
    print('matched',len(ref),len(comp),'max MAE difference',max(y['mae_node_W']for y in comp))
if not __debug__:raise ValueError('requires assertions')
checkpairs()
