"""Independent arithmetic for a single FC-only dry-air test fixture, not a production model.
No dispatch implementation. Fixed room, 14.99 C, no solar, prior steady IT 150 kW.
All heat and electricity use distinct kW/kWh fields. Standard library only.
"""
import math, json
def trajectory(it=614,dt=5):
    if dt not in (2.5,5) or it not in (600,614,950,1050):
        raise ValueError("only the four specified load steps and two grids")
    amb=14.99
    room=24.
    heatcap=5*5000*1.2*1.005
    conductance=(.5*700+.5*1000)/1000+1.2*1.005*5000*.2/3600
    qprev=150+4+conductance*(amb-room)
    per_flow=.55*1.2*1005/1000
    rows=[]
    for j in range(int(900/dt)):
        load=it+4-conductance*(room-amb)
        target=max(0.,load+heatcap*(room-24)/180)
        flow_heat=per_flow*(room-amb)
        ceiling=min(800.,flow_heat*3*34)
        output=min(ceiling,qprev+30*dt,max(0.,qprev-30*dt,target))
        flow=output/flow_heat
        power=flow*700/(1000*.65)
        rate=(load-output)/heatcap
        span=dt
        stopped=(room+span*rate>30)
        if stopped:
            span=(30-room)/rate
        end=room+span*rate
        cross=None
        if room>26:
            cross=0.
        elif end>26:
            cross=(26-room)/rate
        rows.append(dict(start_s=j*dt,duration_s=span,T0_C=room,T1_C=end,Q_load_kW=load,
            Q_req_kW=target,Q_FC_max_kW=ceiling,Q_act_kW=output,P_cool_kW=power,V_req_m3_s=flow,
            short_kW=max(0.,target-output),deficit_kW=max(0.,load-output),
            first_out_s=cross,cap_s=span if target>ceiling else 0.))
        room,qprev=end,output
        if stopped: break
    def integral(k):
        return math.fsum(v[k]*v['duration_s'] for v in rows)/3600
    energy=integral('P_cool_kW')
    valid=math.fsum(v['duration_s'] for v in rows)
    if abs((integral('Q_load_kW')-integral('Q_act_kW'))*3600-heatcap*(room-24))>1e-6:
        raise ArithmeticError('unclosed heat balance')
    stats=dict(valid_s=valid,complete=not stopped,T1_C=room,T_max_C=max(v['T1_C'] for v in rows),
               known_cool_kWh=energy,E_cool_kWh=None if stopped else energy,
               Q_cool_kWh=None if stopped else integral('Q_act_kW'),
               first_out_s=next((v['start_s']+v['first_out_s'] for v in rows if v['first_out_s'] is not None),None),
               stop_s=valid if stopped else None,shortfall_kWh=integral('short_kW'),
               heat_deficit_kWh=integral('deficit_kW'))
    return stats,rows
def report():
    ans={}
    for dt in (5,2.5):
        for it in (600,614,950,1050):
            summary,rows=trajectory(it,dt)
            ans[f'{it}kW_{dt}s']=dict(summary,fc_ceiling_below_request_s=math.fsum(v['cap_s'] for v in rows),
                first_four_steps=rows[:4])
    return ans
if __name__=='__main__':
    print(json.dumps(report(),indent=2,allow_nan=False))
