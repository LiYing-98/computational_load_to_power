"""Check the actual embedded JS in Node against registry literals and independent integer comparisons."""
from base import *
from decimal import ROUND_HALF_UP
def main():
    page=at('reports/decision.html')
    old=E/'reports/decision.html'
    profiles=countmap(rows(at('audit/page_inputs.csv')),'profile')
    observed=countmap(get('known_groups.csv'),'configuration')
    cases=[(name,j,30,r,0,3000,t)for name,j,t,r in itertools.product(profiles,(1,3,10,17),(None,.25,8760),(0,40))]
    orig=len(cases)
    cases+=[(key,*a)for key in profiles for a in [(10,30,0,0,3000,None),(1,50,30,10,3000,.25),(3,130,80,20,5400,8760),(9,24.9,5,10,2800,1.5)]]
    yes=len(cases)
    for i,item in [(0,'other'),(1,-2),(1,.5),(1,0),(1,1000001),(2,0),(3,-1),(4,-1),(5,0),(6,0),(6,-1)]:
        x=list(cases[0]);x[i]=item;cases.append(x)
    def js(p,cases,expression):
        s=p.read_text('utf8').split('<script id="math">')[1].split('</script>')[0]
        s+='\nconst inputs='+json.dumps(cases)+';\nconsole.log(JSON.stringify('+expression+'));'
        result=subprocess.run(['node','-'],input=s.encode(),capture_output=True,timeout=45)
        assert not result.returncode,result.stderr[:400]
        return json.loads(result.stdout)
    data=js(page,cases,'inputs.map(q=>calc(...q))')
    prior=js(old,cases[:orig],'inputs.map(q=>calc(...q))')
    assert len(data)==len(cases)and all(x is None for x in data[yes:])
    details=[]
    def level(b,n,k):
        top=(b/n-k);d=top.quantize(D('.01'),rounding=ROUND_HALF_UP)
        cent=int((Fr(b)/n-Fr(k))*100//1)
        return str(d),('%d.%02d'%(cent//100,cent%100))if cent>=0 else None
    for i,x in enumerate(data[:yes]):
        key,j,h,g,c,ref,t=cases[i]
        origp=profiles[key];m=int(origp['m']);n=m*j
        k=D(origp['g'])+D(origp['c']);w=D(str(h))*1000;den=D(str(ref));u=D(g+c)
        assert close(k,observed[key]['frozen_W'],'1e-10')
        assert x['hosts']==n and (x['display'],x['executable'])==level(w,n,k+u)
        assert (x['history']is not None)==(int(observed[key]['complete'])==0)
        expected=dict(k=k,unit=D(n)/1000,used=k*n/1000,held=u*n/1000,cap=w/n-k-u)
        if t is not None:
            expected.update(unitKWh=D(str(t))*n/1000,knownKWh=D(str(t))*k*n/1000)
        else:assert x['unitKWh']is x['knownKWh']is None
        for name,val in expected.items():
            assert math.isclose(x[name],float(val),abs_tol=1e-8,rel_tol=1e-13)
            if i<orig:assert math.isclose(x[name],prior[i][name],abs_tol=1e-8,rel_tol=1e-13)
        assert len(x['levels'])==2+(j>1)
        for a in x['levels']:
            assert a['n']==a['jobs']*m and (a['display'],a['executable'])==level(w,a['n'],k+u)
            assert close(a['parts'],D(a['n'])*k/1000)
        for z,b in zip(x['fractions'],[1,3,5],strict=True):
            assert z['pct']==b and close(z['one'],den*b/100)and close(z['left'],den*b/100-u)
        details.append(dict(index=i,set='216_replay'if i<orig else'additional',configuration=key,jobs=j,limit_kW=h,g=g,c=c,ref=ref,hours=t,
            nodes=n,display_W=x['display'],executable_W=x['executable'],theoretical_W=x['cap'],known_kW=x['used'],known_kWh=x['knownKWh'],warning=x['history']is not None))
    extra=[('SD-01',10,30,0,0,3000,None,v)for v in ['288.80','288.81','288.8084549983685','288.808454998368500001']]
    tests=js(page,extra,'inputs.map(q=>calc(...q).trial)')
    assert [t['possible'] for t in tests]==[True,False,True,False]
    assert [t['hosts']for t in tests]==['10','9','10','9']
    check=[('SD-01',n,30,u,0,d,a)for n,u,d,a in itertools.product([9,10,11],[0,40],['100','150','175','362.218098650908'],[1,2])]
    curves=js(page,check,'inputs.map(q=>conditional(...q))')
    tab={(t['model'],int(t['count12']),int(t['hosts']),int(t['allowance_ac_W']),D(t['U_W'])):t for t in rows(at('results/capacity_grid.csv')) if t['model'] in ('Delta','HPE')}
    for (_,n,_,u,_,d,a),pair in zip(check,curves,strict=True):
        assert len(pair)==2
        for out in pair:
            ref=tab.pop((out['tag'],a,n,u,D(d)))
            if not ref['input_W']:assert not out['available']
            else:
                assert out['available'] and close(out['ac'],ref['input_W'],'0.00005')and close(out['power'],ref['deployment_kW'],'0.0000005')
                assert out['hosts']==ref['max_single_jobs'] and str(out['possible'])==ref['within']
    assert not tab
    write('tests/page_arithmetic.csv',details)
    info=dict(result='PASS',node=subprocess.check_output(['node','--version']).decode().strip(),page=sha(page),old=sha(old),
       same_old_grid=len(prior),additional=yes-orig,rejections=len(data)-yes,psu_comparisons=2*len(check),exact_decimal=tests,
       method='实际离线页内嵌算式与原页、十进制手算、供电表独立检查。交互测试另存。')
    save('tests/page_math.json',info);print({k:v for k,v in info.items()if k!='exact_decimal'})
if __name__=='__main__':main()
