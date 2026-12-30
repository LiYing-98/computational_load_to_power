"""Collect actual import origins and compare local interfaces to the immutable edition."""
from pathlib import Path
from importlib import import_module
import hashlib, json, sys
N=Path(__file__).resolve().parents[1]
R=N.parents[2]
pkg='JointPower.step1.revision_1_3_2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def collect():
    modules={}
    for name in ['cli']+['src.'+p.stem for p in sorted((N/'src').glob('*.py'))]:
        m=import_module(pkg+'.'+name)
        file=Path(m.__file__).resolve()
        assert file.is_relative_to(N)
        modules[name]=dict(path=file.relative_to(R).as_posix(),sha256=sha(file))
    api=import_module(pkg+'.src.backend')
    functions={}
    for name in ['validate_config','resolve_models','predict_snapshot','simulate_period','resume_simulation']:
        item=getattr(api,name)
        assert item.__module__.startswith(pkg+'.src.')
        functions[name]=item.__module__
    assert api.gpu.resolve.__module__==pkg+'.src.gpu'
    for which in (api.gpu.ref,api.gpu.raw):
        p=Path(which.__file__).resolve()
        modules[which.__name__]=dict(path=p.relative_to(R).as_posix(),sha256=sha(p))
    assert not any(k.startswith('JointPower.step1.revision_1_3.') for k in sys.modules)
    return dict(imports=modules,functions=functions,rules=api.RULES,static=import_module(pkg+'.src.features').RULE_VERSION,
                dependencies=api.dependencies(),runtime_link_to_base=False,professional_layer_digest=api.models())
if __name__=='__main__':
    assert __debug__
    obj=collect()
    dest=(Path(sys.argv[2]) if len(sys.argv)>1 else N)/'evidence/origins.json'
    if dest.exists():assert json.loads(dest.read_bytes())==obj
    else:dest.write_text(json.dumps(obj,indent=1)+'\n',encoding='utf8')
    print('Origins verified',len(obj['imports']),obj['rules']['joint'])

