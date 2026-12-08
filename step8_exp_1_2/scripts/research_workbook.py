"""Export typed, one-way research views with the bundled Node runtime; check saved cell values."""
import json
import math
import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def scalar(v):
    if isinstance(v,(dict,list,tuple)):
        return json.dumps(v,ensure_ascii=False,sort_keys=True)
    if pd.isna(v):
        return None
    if hasattr(v,"item"):
        v=v.item()
    if isinstance(v,float) and not math.isfinite(v):
        return str(v)
    return v


def verify(path,sheets):
    count=0
    with zipfile.ZipFile(path) as book:
        shared=[]
        if "xl/sharedStrings.xml" in book.namelist():
            shared=["".join(n.text or "" for n in s.iter(S+"t"))
                    for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        rels={r.get("Id"):r.get("Target") for r in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
        info=ET.fromstring(book.read("xl/workbook.xml")).find(S+"sheets")
        assert [x.get("name") for x in info]==list(sheets)
        for sheet in info:
            target=rels[sheet.get(R+"id")]
            if target.startswith("/"):
                target=target.lstrip("/")
            else:
                target="xl/"+target
            data=ET.fromstring(book.read(target)).find(S+"sheetData")
            spec=sheets[sheet.get("name")]
            rows=[spec["cols"],*spec["rows"]]
            for i,expected in enumerate(rows):
                actual={}
                if i < len(data):
                    saved=data[i]
                    assert int(saved.get("r"))==i+1
                    for cell in saved:
                        if cell.tag!=S+"c":
                            continue
                        addr=cell.get("r")
                        letters=re.match(r"[A-Z]+",addr).group()
                        ci=0
                        for ch in letters: ci=26*ci+ord(ch)-64
                        tag=cell.get("t"); v=cell.findtext(S+"v")
                        if cell.find(S+"f") is not None or tag=="e":
                            raise ValueError(f"{sheet.get('name')} {addr} unexpected formula/error")
                        if tag=="inlineStr": v="".join(n.text or "" for n in cell.iter(S+"t"))
                        elif v is not None:
                            if tag=="s": v=shared[int(v)]
                            elif tag=="b": v=v=="1"
                            elif tag!="str": v=float(v)
                        actual[ci-1]=v
                for j,want in enumerate(expected):
                    v=actual.get(j)
                    same=(isinstance(v,(int,float)) and math.isclose(want,v,rel_tol=1e-12,abs_tol=1e-12)
                          if isinstance(want,(float,int)) and not isinstance(want,bool)
                          else want==v or (want=="" and v is None))
                    if not same:
                        raise ValueError(f"Saved value mismatch: {sheet.get('name')} row {i+1} col {j+1}: {want!r} vs {v!r}")
                    count+=1
    return count


def ensure_table_filters(path, expected_tables):
    """Preserve the artifact export and supply the table-level OOXML autofilter it omits."""
    ready = path.with_suffix(".filtered.xlsx")
    table_count = 0
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(ready,"w") as target:
        for member in source.infolist():
            contents = source.read(member)
            if re.fullmatch(r"xl/tables/table\d+\.xml",member.filename):
                table_count += 1
                table = ET.fromstring(contents)
                if table.find(S+"autoFilter") is None:
                    table.insert(0,ET.Element(S+"autoFilter",{"ref":table.attrib["ref"]}))
                    contents = ET.tostring(table,encoding="utf-8",xml_declaration=True)
            target.writestr(member,contents)
    if table_count != expected_tables:
        raise ValueError(f"Expected {expected_tables} filterable tables, got {table_count}")
    with zipfile.ZipFile(ready) as saved:
        for member in saved.namelist():
            if re.fullmatch(r"xl/tables/table\d+\.xml",member):
                table = ET.fromstring(saved.read(member))
                if table.find(S+"autoFilter").attrib["ref"] != table.attrib["ref"]:
                    raise ValueError(f"Filter range differs from table range in {member}")
    ready.replace(path)
    return table_count


def write_workbook(destination, sheets):
    path=Path(destination).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Workbook must reside inside the expansion")
    scripts=ROOT/"scripts"
    node=os.environ.get("STEP8_EXP_NODE")
    if not node:
        dep=Path("C:/Program Files/WindowsApps")
        registered=dep/"OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt"/"dependencies/node/bin/node.exe"
        bundled=[registered] if registered.is_file() else sorted(dep.glob("OpenAI.CodexPrimaryRuntime.v*/dependencies/node/bin/node.exe"))
        if not bundled:
            raise RuntimeError("Set STEP8_EXP_NODE to the bundled node executable returned by load_workspace_dependencies")
        node=str(bundled[-1])
    previews=ROOT/"reproducibility"/"workbook_previews"/path.stem
    previews.mkdir(exist_ok=True,parents=True)
    path.parent.mkdir(exist_ok=True,parents=True)
    runtime=ROOT/".runtime"
    runtime.mkdir(exist_ok=True)
    spec={name:dict(cols=list(map(str,df.columns)),
                    rows=[[scalar(v) for v in row] for row in df.itertuples(index=False,name=None)]) for name,df in sheets.items()}
    with tempfile.TemporaryDirectory(dir=runtime) as tmp:
        job=Path(tmp)/"sheets.json"
        # Do not publish the exporter's potentially large intermediate .inspect.ndjson.
        candidate=Path(tmp)/path.name
        job.write_text(json.dumps(dict(output=str(candidate),preview=str(previews),sheets=spec),ensure_ascii=False,allow_nan=False),encoding="utf-8")
        res=subprocess.run([node,str(scripts/"curve_workbook.mjs"),str(job)],cwd=ROOT,
                           capture_output=True,text=True,encoding="utf-8",errors="replace")
        if res.returncode not in [0,3221226505,-1073740791] or "EXPORTED_AND_RENDERED" not in res.stdout:
            raise RuntimeError(f"Workbook creation failed (rc={res.returncode}): {res.stdout[-1400:]} {res.stderr[-2500:]}")
        filter_count=ensure_table_filters(candidate,sum(bool(v["rows"]) for v in spec.values()))
        count=verify(candidate,spec)
        candidate.replace(path)
    receipt={"workbook":path.relative_to(ROOT).as_posix(),"sheets":list(spec),"cells_verified":count,
             "node_exit_code":res.returncode,"preview_count":len(sheets),"verified_filter_tables":filter_count}
    (previews/"verification.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding="utf-8")
    return receipt
