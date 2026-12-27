"""Subset of inherited, repository-resident example inputs. Retain path and hash."""
from lib import *
repo=Path(sys.argv[1]).resolve()
pins={r['path']:r['sha256']for r in rows('audit/pins.csv')}
hist={};origin=[]
for name in 'SD LoRA LoRA_one_named LoRA_staggered four_dense four_spread mixed_real midnight_real transition migration'.split():
    key='Training/step6/exp_1/'+('revision/examples/'if name=='migration'else 'plans/')+'requests/'+name+'.json'
    p=repo/key
    assert sha(p)==pins[key],name
    hist[name]=read(p)
    origin.append(dict(name=name,path=key,sha256=sha(p),purpose='仅继承外给日程，示例主机为代号'))
dump('audit/old_requests.json',hist)
save('audit/old_paths.csv',origin)
