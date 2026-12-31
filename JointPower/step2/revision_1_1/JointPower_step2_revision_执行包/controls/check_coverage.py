"""Structural guard only. Verify mapping of every archived leaf and each new config value.
python -I -S -B -X utf8 check_coverage.py REV
Requires REV/audit/parameter_index.json and a directory REV/configs.
Does not attest semantic coverage or whether an input was consumed.
"""
import argparse,json,sys,math
from pathlib import Path
K=Path(__file__).resolve().parents[1]
def require(b,t):
    if not b: raise ValueError(t)
def unique(it):
    obj=dict(it);require(len(obj)==len(it),'duplicate key');return obj
def reject(s):raise ValueError('invalid JSON number '+s)
def read(f):return json.loads(f.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,parse_constant=reject)
def flatten(v,p=''):
    if isinstance(v,(list,dict)) and v:
        for k,x in (enumerate(v)if type(v)==list else v.items()):
            yield from flatten(x,(p+'.'+str(k)).strip('.'))
    else:
        if type(v)==float: require(math.isfinite(v),'nonfinite '+p)
        yield p
def exact(got,want,label):
    require(got==want,label+' missing='+str(sorted(want-got)[:5])+' extra='+str(sorted(got-want)[:5]))
def validate(rows,old,new):
    seen=set();used=[set(),set()]
    require(type(rows)==list and rows,'rows must be a nonempty list')
    for i,r in enumerate(rows):
        tag=str(i+1);require(type(r)==dict,tag+' row')
        for k in ('id','kind','owner','unit','consumer','policy','test_ref'):
            require(type(r.get(k))==str and r[k].strip() and r[k].strip().lower() not in ('todo','tbd','unknown','?','-'),tag+' '+k)
        tag=r['id'];require(tag not in seen,'duplicate '+tag);seen.add(tag)
        require(r['kind']in ('input','recommended','derived','upstream','model','experiment','metadata','contract','retired'),tag+' kind')
        for j,key in enumerate(('before','after')):
            require(type(r.get(key))==list,tag+' '+key)
            for loc in r[key]:
                require(type(loc)==str and loc not in used[j],tag+' duplicate/invalid '+str(loc))
                used[j].add(loc)
        if not r['before'] and not r['after']:require(type(r.get('non_file'))==str and r['non_file'].strip(),tag+' non_file')
        if r['kind'] in ('input','recommended'):
            for k in ('baseline','change','omitted','invalid'):
                t=r.get('tests',{}).get(k)
                require(type(t)==str and t.strip()and t.strip().lower()not in ('todo','tbd','-','?','n/a'),tag+' missing test id '+k)
    exact(used[0],old,'old');exact(used[1],new,'new')
    return {'scope':'path and reference presence only','semantic_groups':len(rows),'before':len(old),'after':len(new)}
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('rev',type=Path)
    p=a.parse_args().rev
    ref=read(K/'prior/pa_core/fields.json')
    old={v['file']+'#'+v['path'] for v in ref};require(len(old)==len(ref)==763,'historical index')
    new=set()
    for f in sorted((p/'configs').rglob('*.json')):
        for key in flatten(read(f)):
            n=f.relative_to(p/'configs').as_posix()+'#'+key
            require(n not in new,'ambiguous path '+n)
            new.add(n)
    require(new,'no revision JSON configs')
    z=validate(read(p/'audit/parameter_index.json'),old,new)
    print(json.dumps(dict(status='PASS',**z)))
if __name__=='__main__':
    try:main()
    except Exception as ex:
        print(json.dumps(dict(status='FAIL',reason=str(ex)),ensure_ascii=False),file=sys.stderr);sys.exit(1)

