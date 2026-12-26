"""Translate --inputs only into engine calls. Expected values never enter the adapter."""
import argparse,sys,subprocess,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from plan_generate import load,dump,write,generate,aggregate,rows_of_curve,stats
from plan_evaluate import evaluate

def request(name,n,seconds,origin):
    return dict(id=name,scenario='fixture',installed=n,duration_s=seconds,origin=origin,gpu='synthetic',assumption='arithmetic',groups=[])

def model(n,p):
    return dict(gpu='synthetic',tier='toy',business='',cards=n,domain='card_share',p=p)

def record(out,p,m,state=None,until=None):
    dump(out/'input.json',dict(plan=p,registry=m,state=state,until=until))
    st,ev,s=generate(p,m,state_in=state,until_s=until)
    write(out/'events.csv',ev)
    write(out/'groups.csv',st)
    dump(out/'state.json',s)
    return ev

def groups(out,key,t):
    step=t['step_s']
    levels=t['two_groups_W']
    p=request(key,2,len(levels)*step,'2027-01-01T00:00:00+08:00')
    models={}
    for i,pair in enumerate(levels):
        for j,value in enumerate(pair):
            tag=f'{i}_{j}'
            p['groups'].append(dict(id=tag,cards=[j],start_s=i*step,end_s=(i+1)*step,mode='ongoing',tier='toy',registry_id=tag))
            if value is not None:
                models[tag]=model(1,dict(base_W=value))
    ev=record(out,p,models)
    rows=list(rows_of_curve(aggregate(ev,2),step,p))
    write(out/'windows.csv',rows)
    q=stats(rows)
    dump(out/'metrics.json',q)
    ans={k:q[k] for k in ('known_bins','known_adjacent_pairs','known_min_W','known_max_W','known_ramp_W','known_kWh','total_kWh','total_peak_W')}
    return dict(known_W=[r['known_supported_W'] for r in rows],total_W=[r['mean_W'] for r in rows],**ans)

def clock(out,key,t):
    meta=t.get('metadata',dict(plan_id=key,domain='group',group_key='g1',clock_origin=t.get('clock_origin')))
    triples=t.get('group_intervals_s_W') or [(0,t['duration_s'],t['prediction_W'])]
    ev=[dict(**meta,scenario_id='fixture',seed=2412,start_s=x,end_s=y,group_W=w,cards=1,card_ids='0',state='active') for x,y,w in triples]
    write(out/'events.csv',ev)
    if 'observed_gap_s' in t:
        a,b=t['observed_gap_s']
        obs=[dict(**meta,start_s=x,end_s=y,left_W=t['observation_W'],right_W=t['observation_W'],valid=v)
              for x,y,v in [(0,a,1),(a,b,0),(b,t['duration_s'],1)] if y>x]
    else:
        obs=[dict(**meta,start_s=x,end_s=y,left_W=t.get('observation_W',w+t.get('observed_minus_predicted_W',0)),
                  right_W=t.get('observation_W',w+t.get('observed_minus_predicted_W',0)),valid=1) for x,y,w in triples]
    write(out/'observed.csv',obs)
    def run(label,mode='calendar',coverage=.95,change=None):
        local=[dict(r,**(change or {})) for r in obs]
        write(out/f'{label}_input.csv',local)
        windows,s=evaluate(ev,local,'g1',coverage=coverage,clock=mode)
        write(out/f'{label}_windows.csv',windows)
        write(out/f'{label}_scores.csv',s)
        return {k:[r for r in windows if r['scale_s']==k] for k in (60,900,3600)}, {r['scale_s']:r for r in s}
    if key=='C01':
        w,s=run('natural')
        z,_=run('relative','relative')
        edges=lambda k:[w[k][0]['start_s']]+[r['end_s'] for r in w[k]]
        means=lambda k:[r['predicted_W'] for r in w[k]]
        plan=request(key,1,t['duration_s'],t['clock_origin'])
        total=list(rows_of_curve(aggregate(ev,1),0,plan))
        write(out/'total.csv',total)
        return dict(calendar_q_edges_s=edges(900),calendar_q_W=means(900),calendar_h_edges_s=edges(3600),calendar_h_W=means(3600),
                    scored_calendar_q=s[900]['n'],scored_calendar_h=s[3600]['n'],calendar_q_MAE_W=s[900]['MAE_W'],
                    calendar_h_MAE_W=s[3600]['MAE_W'],relative_first_q_W=z[900][0]['predicted_W'],planned_kWh=total[0]['known_kWh'])
    result={}
    if key=='C02':
        for label,cov in [('at95',.95),('at99',.99)]:
            _,s=run(label,coverage=cov)
            result[label]=dict(minute_count=s[60]['n'],quarter_count=s[900]['n'],hour_count=s[3600]['n'],
                               quarter_valid_s=s[900]['valid_s'],quarter_MAE_W=s[900]['MAE_W'])
    else:
        for label,fields in t['observed_overrides'].items():
            try:
                _,s=run(label,change=fields)
                result[label]=dict(quarter_count=s[900]['n'],quarter_MAE_W=s[900]['MAE_W'])
            except ValueError as e:
                result[label]=str(e)
        dump(out/'raw_results.json',result)
    return result

def startup(out,t):
    n=t['cards']
    m={'test':model(n,dict(base_W=t['base_W_card'],start_s=t['start_s'],loss_Wh=t['loss_Wh_card']))}
    g=dict(id='test',cards=list(range(n)),tier='toy',registry_id='test',mode='enter',start_s=0)
    p=request('A01',n,t['duration_s'],t['clock_origin'])
    p['groups']=[g]
    def simulate(label,plan,cursor=None):
        ev=record(out/label,plan,m,cursor)
        rows=list(rows_of_curve(aggregate(ev,n),900,plan))
        write(out/label/'windows.csv',rows)
        r=rows[-1]
        return dict(mean_W=r['mean_W'],energy_kWh=r['total_kWh'])
    direct=simulate('direct',p)
    record(out/'first',p,m,until=t['cut_s'])
    resumed=simulate('resumed',p,load(out/'first/state.json'))
    q=dict(p,duration_s=t['duration_s']-t['cut_s'],origin=t['second_origin'],groups=[dict(g,mode='ongoing',age_s=t['age_s'])])
    return dict(direct=direct,resumed=resumed,independent=simulate('independent',q))

def adapter(inputs,out):
    result={}
    for name,t in inputs.items():
        path=out/name
        result[name]=groups(path,name,t) if name.startswith('G') else startup(path,t) if name=='A01' else clock(path,name,t)
    return result

def run(out):
    out=out/'results/r01/fixtures'
    out.mkdir(parents=True,exist_ok=True)
    cmd=[sys.executable,'-B',str(ROOT/'tests/fixtures/check_examples.py')]
    def check(*options):
        return subprocess.check_output([*cmd,*options],encoding='utf-8')
    stamp=check()
    (out/'fixture_inputs.json').write_text(check('--inputs'),encoding='utf-8')
    reply=adapter(load(out/'fixture_inputs.json'),out)
    path=out/'fixture_actual.json'
    dump(path,reply)
    stamp+=check('--actual',str(path))
    (out/'receipt.txt').write_text(stamp,encoding='utf-8')
    print(stamp,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    run(parser.parse_args().out)

