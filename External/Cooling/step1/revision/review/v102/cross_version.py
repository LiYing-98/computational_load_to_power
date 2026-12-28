"""Cross-version export audit. Standard library only, no model or checker imports.

Each completed.json must cover its own actual files. Compare all bytes and decompress
both copies of every gzip. For unequal CSV content compare every cell in record order,
except for the two strict grids, which are paired by candidate. For JSON compare leaf
values including types, independent of object key order. Never suppress small changes.
"""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
from collections import Counter
from pathlib import Path

MANIFEST = "completed.json"
GRIDS = {"flex.csv": 5, "refined/flex.csv": 2.5}
KEYS = ("strategy", "mass_mode", "request", "duration_min")
CHECK = ("feasible", "reason", "first_limit", "failure_s", "release_s",
         "duration_bound_s", "recovered", "recovery_s", "qualified_min_kW")
NONE = object()
TOL = 1e-6


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path, unzip=False):
    reader = gzip.open if unzip else open
    with reader(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def inventory(folder):
    hashes = {p.relative_to(folder).as_posix(): sha(p)
              for p in sorted(folder.rglob("*")) if p.is_file()}
    m = read_json(folder / MANIFEST)
    require(m["sha256"] == {k: v for k, v in hashes.items() if k != MANIFEST},
            f"{folder.name}: missing, extra or changed exports")
    require(len(hashes) == 100 and not m["formal"] and not m["field_accuracy_verified"],
            f"{folder.name}: unexpected scope")
    for name in ("effective.json", "transfer.json"):
        require(read_json(folder / name)["version"] == m["version"],
                f"{folder.name}: inconsistent version in {name}")
    return hashes, m


def table(path):
    reader = gzip.open if path.suffix == ".gz" else open
    with reader(path, "rt", encoding="utf-8-sig", newline="") as stream:
        source = csv.reader(stream, strict=True)
        fields = next(source)
        require(len(set(fields)) == len(fields), "duplicate column in " + path.name)
        yield fields
        for row in source:
            require(len(fields) == len(row), f"{path.name}: bad row {source.line_num}")
            yield dict(zip(fields, row))


def show(value):
    if value is NONE:
        return "<absent>"
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def number(value):
    if type(value) in (str, int, float):
        try:
            n = float(value)
        except ValueError:
            return None
        if math.isfinite(n):
            return n
    return None


def differences(left, right, fields=()):
    """Return differing leaves, distinguishing absent, null, false, zero and empty text."""
    if type(left) is type(right):
        if isinstance(left, dict):
            for k in sorted(left.keys() | right.keys()):
                yield from differences(left.get(k, NONE), right.get(k, NONE), fields + (k,))
            return
        if isinstance(left, list):
            for i, (a, b) in enumerate(itertools.zip_longest(left, right, fillvalue=NONE)):
                yield from differences(a, b, fields + (str(i),))
            return
        if left == right:
            return
    yield fields, left, right


def classify(name, fields, x, y):
    col = fields[-1]
    if col == "version":
        return "version"
    if name == MANIFEST and fields[0] in ("sha256", "inputs_sha256"):
        return fields[0]
    if col in ("$headers", "$order"):
        return "layout"
    if col in {"first_limit", "failure_s", "reason", "stop_reason", "first_stop_s",
               "stop_s", "stopped_s", "actual_stop_s", "baseline_failure_s"}:
        return "diagnostic"
    if x is NONE or y is NONE:
        return "schema_or_row"
    if number(x) is not None and number(y) is not None:
        return "numeric" if number(x) != number(y) else "representation"
    return "other"


class ChangeLog:
    def __init__(self, name, writer):
        self.name, self.writer = name, writer
        self.counts = Counter()
        self.fields = Counter()
        self.maximum = {}
        self.numeric = self.over = 0
        self.repeat = {}

    def add(self, record, fields, x, y):
        kind = classify(self.name, fields, x, y)
        field = "/".join(k.replace("~", "~0").replace("/", "~1") for k in fields)
        self.counts[kind] += 1
        self.fields[field] += 1
        dx = None
        if number(x) is not None and number(y) is not None:
            dx = abs(number(y) - number(x))
            if dx:
                self.numeric += 1
                self.over += dx > TOL
                self.maximum[field] = max(dx, self.maximum.get(field, 0))
        # Fold only repeated empty-field schema additions/removals in CSV exports.
        if (x is NONE and y == "") or (y is NONE and x == ""):
            tag = (field, kind, show(x), show(y))
            if tag not in self.repeat:
                self.repeat[tag] = [record, 0]
            self.repeat[tag][1] += 1
        else:
            self.writer.writerow((self.name, record, field, kind, show(x), show(y), dx, 1))

    def finish(self):
        for tag, (record, count) in self.repeat.items():
            self.writer.writerow((self.name, record, *tag, None, count))


def pair_grid(name, rows, manifest):
    data = {}
    for row in rows:
        key = tuple(row[k] for k in KEYS)
        require(key not in data, f"duplicate key {name} {key}")
        require(row["complete"] == "true" and row["feasible"] in {"true", "false"}
                and (row["qualified_min_kW"] != "") == (row["feasible"] == "true"),
                f"invalid grid result {name} {key}")
        data[key] = row
    require(len(data) == manifest["flex_rows"] == 273, "grid key count " + name)
    feasible = sum(r["feasible"] == "true" for r in data.values())
    require(feasible == manifest["feasible" if GRIDS[name] == 5 else "refined_feasible"],
            "manifest feasible count " + name)
    return data


def compare_csv(a, b, log, manifests, grid_writer, grids):
    name = log.name
    x, y = table(a), table(b)
    ha, hb = next(x), next(y)
    if ha != hb:
        log.add("header", ("$headers",), ha, hb)
    if name in GRIDS:
        l = pair_grid(name, x, manifests[0])
        r = pair_grid(name, y, manifests[1])
        require(l.keys() == r.keys(), "unmatched candidate keys " + name)
        if list(l) != list(r):
            log.add("grid", ("$order",), "original", "reordered")
        changed = Counter()
        for k, lhs in l.items():
            rhs = r[k]
            altered = []
            for fields, old, new in differences(lhs, rhs):
                log.add("|".join(k), fields, old, new)
                changed[fields[0]] += 1
                altered.append(fields[0])
            grid_writer.writerow((GRIDS[name], *k, *(lhs[f] for f in CHECK),
                                  *(rhs[f] for f in CHECK), "|".join(altered)))
        def counts(data):
            return dict(Counter(row["reason"] or "ok" for row in data.values()))
        grids[name] = dict(keys=len(l), left=counts(l), right=counts(r),
                           changes=dict(changed), common_checks_unchanged=not set(CHECK) & changed.keys())
    else:
        for i, (lhs, rhs) in enumerate(itertools.zip_longest(x, y, fillvalue=NONE), 1):
            if lhs == rhs:
                continue
            for fields, old, new in differences(lhs, rhs):
                log.add(i, fields or ("$row",), old, new)


def compare_file(a, b, log, manifests, grid_writer, grids, raw_equal):
    name = log.name
    gz = name.endswith(".csv.gz")
    old = sha(a, True) if gz else None
    new = sha(b, True) if gz else None
    same = old == new if gz else raw_equal
    if name in GRIDS or not same:
        if name.endswith(".json"):
            left, right = read_json(a), read_json(b)
            for fields, x, y in differences(left, right):
                log.add("JSON", fields, x, y)
        elif name.endswith(".csv") or gz:
            compare_csv(a, b, log, manifests, grid_writer, grids)
        else:
            raise ValueError("unhandled payload " + name)
    log.finish()
    return same, old, new


def run(left, right, out):
    require(all(not out.is_relative_to(p) for p in (left, right)), "output inside exports")
    a, l = inventory(left)
    b, r = inventory(right)
    require(a.keys() == b.keys() and GRIDS.keys() <= a.keys(), "file sets differ")
    require(l["inputs_sha256"] == r["inputs_sha256"], "different input maps")
    out.mkdir(parents=True, exist_ok=False)
    grids, totals, raw_changes, details = {}, Counter(), [], {}
    zipped = zipped_equal = numeric = over = 0
    with ((out / "files.csv").open("x", encoding="utf-8", newline="") as f,
          (out / "changes.csv").open("x", encoding="utf-8", newline="") as c,
          (out / "grid.csv").open("x", encoding="utf-8", newline="") as g):
        files, changes, grid = map(csv.writer, (f, c, g))
        files.writerow(("file", "raw_equal", "payload_equal", "old_sha256", "new_sha256",
                        "old_unzipped_sha256", "new_unzipped_sha256", "changed_fields",
                        "numeric_changes", "abs_gt_1e-6", "categories"))
        changes.writerow(("file", "record_or_key", "field", "category", "left_json",
                          "right_json", "abs_diff", "count"))
        grid.writerow(("dt_s", *KEYS, *("left_" + k for k in CHECK), *("right_" + k for k in CHECK),
                       "changed_fields"))
        for name in sorted(a):
            raw = a[name] == b[name]
            log = ChangeLog(name, changes)
            same, old, new = compare_file(left / name, right / name, log, (l, r), grid, grids, raw)
            if not raw:
                raw_changes.append(name)
                details[name] = dict(categories=log.counts, changes=log.fields,
                                     max_abs=log.maximum, payload_equal=same)
            if old is not None:
                zipped += 1
                zipped_equal += same
            numeric += log.numeric
            over += log.over
            totals.update(log.counts)
            files.writerow((name, raw, same, a[name], b[name], old, new, len(log.fields),
                            log.numeric, log.over, show(log.counts)))
    orders = {k: list(l[k]) == list(r[k]) for k in ("sha256", "inputs_sha256")}
    orders["root"] = list(l) == list(r)
    result = dict(comparison_complete=True, formal=False, left=left.name, right=right.name,
                  versions=[l["version"], r["version"]], files=len(a),
                  manifest_hashes=[a[MANIFEST], b[MANIFEST]], manifests_verified=True,
                  input_hashes_equal=True, input_count=len(l["inputs_sha256"]),
                  manifest_key_order_equal=orders, raw_changes=raw_changes,
                  gzip_count=zipped, gzip_payload_equal_count=zipped_equal,
                  differences=totals, numeric_changes=numeric, abs_gt_1e_6=over,
                  grids=grids, details=details,
                  method="SHA-256 of raw and decompressed bytes. Changed JSON by field, strict grids by key, other CSV by 1-based data record. No numerical differences suppressed. Null, blank and <absent> distinct. Repeated added/removed blank cells grouped at first record. Review changes separately.")
    (out / "summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8", newline="\n")
    print(len(a), "files,", len(raw_changes), "raw differences,", numeric,
          "numerical changes,", sum(v["keys"] for v in grids.values()), "grid keys checked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("left", "right", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    run(args.left.resolve(), args.right.resolve(), args.out.resolve())
