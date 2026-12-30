"""Run the production entry in an isolated process. No reference calculation."""
import sys, json
from pathlib import Path
from hashlib import sha256


def run(src, data, out):
    sys.path.insert(0,str(src))
    import cooling21 as model
    import settings21 as settings
    if settings.VERSION!='cooling21/2.1.2':
        raise ValueError('unexpected version')
    for module in (model,settings):
        if Path(module.__file__).resolve().parent!=src:
            raise ValueError('mixed model path')
    result = dict(version=settings.VERSION,
                  hashes={p.relative_to(src).as_posix():sha256(p.read_bytes()).hexdigest()
                          for p in sorted(src.rglob('*')) if p.is_file() and '__pycache__' not in p.parts},
                  cases={})
    for x in json.loads(data.read_text('utf8')):
        c=model.Config(x['config'], x['strategy'])
        rows=[]
        state=None
        for item in x['trajectory']:
            y=model.step(state,item['inputs'],item['action'],item['inputs']['duration_s'],c)
            rows.append(y)
            if not y['complete']:
                break
            state=json.loads(json.dumps(y['next_state'],allow_nan=False))
        result['cases'][x['name']]=dict(uid=c.uid,eta=c.eta,steps=rows)
    with out.open('x',encoding='utf8') as f:
        json.dump(result,f,allow_nan=False,ensure_ascii=False,separators=(',',':'))


if __name__=='__main__':
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
