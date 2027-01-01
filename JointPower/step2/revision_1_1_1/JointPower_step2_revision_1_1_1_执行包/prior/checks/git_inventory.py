"""Usage: python -I -S -B git_inventory.py STAGE GIT_REPO. The local repo must contain the pinned Git tree."""
from pathlib import Path
from subprocess import check_output
import hashlib,sys,json
root,git=map(Path,sys.argv[1:3])
commit="9282fc52f11964b6955548bb4627a0cd47eab30e"
ref=commit+":JointPower/step2/revision_1_1"
data=check_output(["git","-C",str(git),"ls-tree","-r","-z",ref]).decode().rstrip(chr(0)).split(chr(0))
gitfiles={x.split(chr(9))[1]:x.split(chr(9))[0].split()[2] for x in data}
items=json.loads((root/'manifest.json').read_bytes())['files']
for name,row in items.items():
    body=(root/name).read_bytes()
    assert hashlib.sha256(body).hexdigest()==row['sha256'],name
    assert hashlib.sha1(b'blob %d'%len(body)+bytes(1)+body).hexdigest()==gitfiles[name],name
paths=set(check_output(['git','-C',str(git),'ls-tree','-r','--name-only','-z',commit]).decode().split(chr(0)))
deps=set(json.loads((root/'contracts/dependencies.json').read_bytes()))
print(json.dumps(dict(commit=commit,checked=len(items),in_tree=len(gitfiles),additional=sorted(set(gitfiles)-set(items)),dependencies=len(deps),not_found_at_declared_path=sorted(deps-paths)),indent=2))
