"""Versioned CSV/JSON exports with strict missing-value and non-overwrite rules."""
import csv
import gzip
import io
import json
from math import isfinite
from pathlib import Path

from .physics import require


def fresh(folder):
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=False)
    return path


def cell(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        require(isfinite(v), "cannot export nonfinite numeric cell")
    return v


def table(path, records, *, fields=None):
    """Write UTF-8 LF, retaining round-trip float precision. Empty columns represent None."""
    path = Path(path)
    it = iter(records)
    row = next(it, None)
    require(row is not None or fields, f"no rows or schema for {path.name}")
    keys = fields or tuple(row)
    def emit(f):
        w = csv.writer(f, lineterminator="\n")
        w.writerow(keys)
        if row is not None:
            require(row.keys() == set(keys), f"initial schema mismatch in {path.name}")
            w.writerow([cell(row[k]) for k in keys])
            for r in it:
                require(len(r) == len(keys), f"schema mismatch in {path.name}")
                w.writerow([cell(r[k]) for k in keys])
    if path.suffix == ".gz":
        with path.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb",
                                                    compresslevel=6, mtime=0) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf8", newline="") as stream:
                emit(stream)
    else:
        with path.open("x", encoding="utf8", newline="") as stream:
            emit(stream)


def save(path, data):
    body = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        stream.write(body)
