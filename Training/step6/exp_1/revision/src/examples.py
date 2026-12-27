"""Extract the recorded raw requests and unmodified answers for decision-critical edge cases."""
from base import *
def main():
    names={'roundtrip_9':'capacity_9','roundtrip_10':'capacity_10','one_attowatt':'decimal_precision','negative':'deficit','zero_limit':'zero_limit'}
    traces=[(names[r['case']],r)for r in read(at('tests/accuracy_calls.json'))if 'case'in r and r['case'] in names]
    for r in read(at('tests/tolerance_calls.json')):
        q=json.loads(r['stdin'])
        if q['tolerance_fraction']==.03 and q['overestimate_per_host_W']['R']==50:
            traces.append(('annual_50'if q['overestimate_per_host_W']['G']==0 else'tolerance_3',r))
    proof=[]
    for name,r in traces:
        text('examples/requests/'+name+'.json',r['stdin']);text('examples/responses/'+name+'.json',r['stdout'])
        result,item=cli(r['stdin'],path=at('examples/requests/'+name+'.json'))
        assert result==json.loads(r['stdout'])
        proof.append(dict(id=name,**item))
    save('tests/example_files.json',proof)
    labels=[]
    for n in sorted(at('examples/requests').glob('*.json')):
        q=read(n);y=read(at('examples/responses/'+n.name))
        labels.append(dict(name=n.stem,request='examples/requests/'+n.name,response='examples/responses/'+n.name,
            entry=q.get('op',q.get('mode','inventory')),status=y['status'],evidence=y.get('grade',y.get('scope')),
            warnings=len(y.get('history_warnings',[])),verified=y.get('independently_verified'),approved=y.get('approved')))
    write('examples/index.csv',labels)
    print('examples',len(labels),len(proof))
if __name__=='__main__':main()
