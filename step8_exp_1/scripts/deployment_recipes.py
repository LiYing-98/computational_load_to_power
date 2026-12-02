"""Report literal flat YAML settings by scan. An omitted setting is not a disabled setting."""
import re
import pandas as pd
from sources import ROOT, REPO, digest

def main():
    data=ROOT/"01_data"
    rows=pd.read_parquet(data/"run_master.parquet",columns=["scan_group_id","deployment_recipe_path","deployment_recipe_sha256"]).drop_duplicates()
    assert rows.scan_group_id.is_unique
    settings=[]
    for row in rows.itertuples(index=False):
        path=REPO/"step8"/row.deployment_recipe_path
        assert digest(path)==row.deployment_recipe_sha256
        vals={}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match=re.fullmatch(r"([a-z][a-z0-9-]*):\s*(.*)",line)
            if not match:
                raise ValueError(f"Expected flat deployment recipe in {path.name}: {line}")
            field,value=match.groups()
            assert field not in vals
            vals[field]=value
        settings.append({**row._asdict(),**vals})
    df=pd.DataFrame(settings)
    for name in ("enable-prefix-caching","enable-chunked-prefill","scheduling-policy",
                 "kv-cache-dtype","gpu-memory-utilization","server-version"):
        if name not in df:
            df[name]=None
    df.to_csv(data/"deployment_recipe_settings.csv",index=False,na_rep="not recorded in recipe")

if __name__=="__main__":
    main()

