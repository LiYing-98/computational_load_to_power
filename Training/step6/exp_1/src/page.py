"""Make a single offline page; test its actual JavaScript with Node, not a reimplementation."""
from common import *
from decimal import Decimal
def render():
    cfg={}
    cpus={r['business']:r for r in rows(F/'Training/step5/revision/registry/applicability.csv')
          if r['model']=='C1' and r['platform']=='Kestrel_EPYC9554x2_H100x4'}
    groups={r['configuration']:r for r in rows(B/'results/known_groups.csv')}
    for r in rows(F/'Training/step4/revision/registry/parameters.csv'):
        if not (r['tier']=='B1' and r['gpu']=='H100' and r['model_id']=='F' and r['registry_id'].startswith('S01_')):continue
        biz=r['business'];m=int(r['cards'])//4;key=f'{biz}-{m:02}'
        g=4*float(r['value']);c=float(cpus[biz]['value'])
        assert r['unit']=='W/card' and cpus[biz]['unit']=='W/node'
        assert m==int(groups[key]['hosts_per_job']) and abs(g+c-float(groups[key]['frozen_W']))<1e-8 and key not in cfg
        cfg[key]=dict(title=f"{m} 台{'扩散' if biz=='SD' else ' LoRA'} · {m*4} 卡",m=m,g=g,c=c)
    assert len(cfg)==len(groups)==9
    template=B/'src/decision.html'
    body=template.read_text(encoding='utf-8').replace('__REFERENCE__',json.dumps(dict(sorted(cfg.items(),key=lambda i:(i[0][:1]!='S',i[1]['m']))),ensure_ascii=False,separators=(',',':')))
    out=at('reports/decision.html')
    out.write_bytes(body.replace('\r\n','\n').encode('utf-8'))
    js=body.split('<script id="math">')[1].split('</script>')[0]
    cases=[[key,*args]for key in cfg for args in ((10,30,0,0,3000,None),(1,50,30,10,3000,.25),(3,130,80,20,5400,8760),(9,24.9,5,10,2800,1.5))]
    ok=len(cases)
    for index,z in [(0,'other'),(1,-2),(1,.5),(1,0),(1,1000001),(2,0),(3,-1),(4,-1),(5,0),(6,0),(6,-1)]:
        a=cases[0].copy();a[index]=z;cases.append(a)
    js+='\nconsole.log(JSON.stringify('+json.dumps(cases)+'.map(x=>calc(...x))))'
    result=json.loads(subprocess.run(['node','-'],input=js.encode(),capture_output=True,check=True).stdout)
    assert len(result)==len(cases) and all(v is None for v in result[ok:])
    checks=[]
    for args,outcome in zip(cases[:ok],result):
        key,j,h,g,c,d,t=args;n=int(groups[key]['hosts_per_job'])*j
        k=Decimal(groups[key]['frozen_W']);w=Decimal(str(h))*1000
        ref={'hosts':n,'cap':w/n-k-g-c,'used':n*k/1000,'k':k,'unit':n/1000,'held':n*(g+c)/1000}
        for v in ('unit','used'):
            field='unitKWh'if v=='unit'else 'knownKWh'
            if t is not None:ref[field]=float(ref[v])*t
            else:assert outcome[field] is None
        errors=[abs(outcome[f]-float(value))for f,value in ref.items()]
        for item in outcome['levels']:
            assert item['n']==item['jobs']*(n//j)
            errors.extend((abs(item['cap']-float(w/item['n']-k-g-c)),abs(item['parts']-float(k*item['n']/1000))))
        for f,pct in zip(outcome['fractions'],(1,3,5),strict=True):
            assert f['pct']==pct and f['one']==d*pct/100 and f['left']==d*pct/100-g-c
        assert max(errors)<1e-8
        checks.append(dict(inputs=args,cap_W=outcome['cap'],actual_hosts=n,max_abs_deviation=max(errors)))
    save('tests/page.json',dict(status='PASS',runtime=subprocess.check_output(['node','--version']).decode().strip(),page_sha256=sha(out),template=sha(template),
                                 valid=ok,rejected=len(cases)-ok,method='actual JS of page vs registry-independent known_groups and Decimal; W, kW, kWh, integer counts',details=checks))
    print('PASS',ok,len(cases)-ok,out.name)
if __name__=='__main__':render()
