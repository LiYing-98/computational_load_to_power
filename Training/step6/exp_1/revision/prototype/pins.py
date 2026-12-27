"""Pinned inputs. Runtime can verify them but never replaces a user file."""
from pathlib import Path
import hashlib,os
HERE=Path(__file__).resolve().parents[1]
LOCAL={
    "catalog.csv": "5927d3ded8390ada15c46db8abb6fcf6dbdeb36ca3e537007cd1dcf5136b1510",
    "source_points.csv": "a0ff99ba5522a9b3a99a12d2e8ae32a52a7ca10f70804c5920abe06846e66ddf",
    "base_known_groups.csv": "a00db5aae764b192908975bcd25fc9e243cd9d5736e6606bba2ce00bf5b4ef04",
    "trial_inputs.csv": "accda2d455d1a762c943068b5546c75692d69ce649a6a206eba105be23ac77c1"
}
HISTORY={
    "Training/step4/revision/registry/parameters.csv": "a5fdedf0753bd77d68b1f62e68d875126e1c3bbde15b9e23ad2339d408ee8110",
    "Training/step5/revision/registry/applicability.csv": "3f2a223526c0c0b0733edd9356a922a61a1af1781021d94a89e27e3ba2fa5814",
    "Training/step6/revision/prototype/scenario.py": "8ad87f0812fb80888ca37615bca192cc4e1a7f36790ba1931ea6954dd4c4d580",
    "Training/step6/revision/prototype/src/base.py": "39810236a17b2a82a66ca6bef07747ece1cf783aba70622166eeac821fc8df79",
    "Training/step6/revision/prototype/src/meter.py": "043cf3aa04b8c7936c7c2e40f436231b0a48331fee42042b68688fe712d2b063",
    "Training/step6/revision/prototype/src/planner.py": "0fe84614bf90580d43d0fe4ec8488dc1447e4256063fccbbc25ad56158b81c45"
}
def checked(root,n,h):
    p=root/n
    if not p.resolve().is_relative_to(root):raise ValueError('dependency outside root: '+n)
    with p.open('rb')as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=h:raise ValueError('SHA256 mismatch / 冻结依赖摘要不符 '+n)
    return p
def local(n):
    return checked(HERE,'config/'+n,LOCAL[n])
def pinned():
    if 'EX1_FIXED' in os.environ:
        if not os.environ['EX1_FIXED'].strip():raise FileNotFoundError('EX1_FIXED')
        root=Path(os.environ['EX1_FIXED']).resolve()
    else:
        if len(HERE.parents)<4:raise FileNotFoundError('EX1_FIXED')
        root=HERE.parents[3].resolve()
    for n,h in HISTORY.items():checked(root,n,h)
    return root,root/'Training/step6/revision/prototype/scenario.py'
