"""Compare a fresh export with fixed JointPower acceptance data. Uses only the Python standard library."""
import argparse
import csv
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parent
TABLES = {
    "gpu": ("gpu_expected.csv", ("L","B","pair_id")),
    "endpoint": ("endpoint_expected.csv", ("case","L","B","ref_id")),
    "training": ("training_expected.csv", ("template","job_cards")),
    "native": ("training_native.csv", ("configuration",)),
}
NUM = {"ref_W","model_W","precap_W","limit_W","used_W","card_W","G_W","Cp_W","K_W","job_gpu_W","k_raw","k_used","rho"}

def read(path, fields, key):
    data = {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        columns = rd.fieldnames
        if not columns or len(set(columns)) != len(columns):
            raise ValueError("Missing or duplicate headers: " + str(path))
        if fields is not None and not set(fields).issubset(columns):
            raise ValueError("Missing columns: " + repr(sorted(set(fields) - set(columns))))
        for row in rd:
            if None in row or any(row.get(k) in (None,"") for k in (fields or columns)):
                raise ValueError(f"Empty required field or extra data, line {rd.line_num}")
            pk = tuple(row[k] for k in key)
            if pk in data:
                raise ValueError("Duplicate key: " + repr(pk))
            data[pk] = row
    if not data:
        raise ValueError("Empty file: " + str(path))
    return columns, data

def compare(kind, path):
    filename, key = TABLES[kind]
    reference = ROOT / filename
    if path.samefile(reference):
        raise ValueError("Use an independent export, not the expectation file")
    cols, ref = read(reference, None, key)
    _, actual = read(path, cols, key)
    missing = sorted(ref.keys() - actual.keys())
    extra = sorted(actual.keys() - ref.keys())
    sample = []
    count = 0
    errors = {k:0.0 for k in cols if k in NUM}
    for pk in sorted(ref.keys() & actual.keys()):
        for col in cols:
            s, t = ref[pk][col], actual[pk][col]
            match = s == t
            if col in NUM:
                a, b = float(s), float(t)
                if not (math.isfinite(a) and math.isfinite(b)):
                    raise ValueError(f"Non-finite {col} for {pk!r}")
                d = abs(a-b)
                if not math.isfinite(d):
                    raise ValueError("Difference overflow")
                errors[col] = max(errors[col], d)
                if col == "rho":
                    match = a == b
                elif col.startswith("k_"):
                    match = math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)
                else:
                    match = math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-6)
            if not match:
                count += 1
                if len(sample)<10:
                    sample.append(dict(key=pk,column=col,expected=s,actual=t))
    return {"check":"numerical_export_only","table":kind,"pass":not (count or missing or extra),
            "expected_rows":len(ref),"actual_rows":len(actual),"missing_rows":len(missing),
            "extra_rows":len(extra),"mismatched_cells":count,"max_abs_diff":errors,
            "first_missing":missing[:5],"first_extra":extra[:5],"differences":sample}

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=tuple(TABLES))
    cli.add_argument("actual", type=Path)
    args=cli.parse_args()
    try:
        result = compare(args.kind, args.actual)
    except (ValueError, OSError, csv.Error, KeyError, OverflowError) as ex:
        print(json.dumps({"pass":False,"error":str(ex)},ensure_ascii=False))
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    return 0 if result["pass"] else 1

if __name__ == "__main__":
    sys.exit(main())

