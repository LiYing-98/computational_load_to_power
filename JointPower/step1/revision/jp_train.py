"""R1b planning adapter for the native Training Step7/revision F+C1, no scheduling."""
from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime, timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile


REV = Path(__file__).resolve().parent
PLATFORM = "Kestrel_EPYC9554x2_H100x4"
HARDWARE = dict(hardware_id="Kestrel", gpu_model="H100_SXM_80GB", installed_gpus=4,
                cpu_model="EPYC9554", sockets=2, cooling="air")
BOUNDARY = "host_AC_minus_G_Cp"
DOMAIN = "RAPL_top0+2_proxy"
TR = "Training/step7/revision"
TZ = timedelta(hours=8)


def _require(ok, msg):
    if not ok:
        raise ValueError(msg)


def _date(s):
    t = datetime.fromisoformat(s)
    _require(t.utcoffset() == TZ and t.isoformat(timespec="seconds") == s, f"clock {s}")
    return t


def _csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _n(v, name):
    _require(type(v) in (int,str) and str(v).isascii() and str(v).isdigit(), name)
    return int(v)


def _identity(row):
    return {k: _n(row[k], k) if k in ("installed_gpus","sockets") else row[k] for k in HARDWARE}


def _rp(row, catalog):
    """Use exactly one active-host gap. Borrowing is opt-in and explicitly graded."""
    profile = catalog["profiles"][row["power_profile_id"]]
    _require(profile.get("residual_mode") == "replace_Rp", "expected replace_Rp")
    label = profile.get("rp_source")
    grade = profile.get("rp_grade", "sensitivity")
    boundary = profile.get("rp_boundary", BOUNDARY)
    state = profile.get("rp_state", "active")
    _require(isinstance(label, str) and label.strip() and boundary == BOUNDARY and state == "active"
             and grade in {"sensitivity", "matched_scenario"}, f"Rp evidence/state/boundary: {row['host_id']}")
    donor = profile.get("borrow_profile")
    mismatch = []
    if donor is not None:
        _require("Rp_W" not in profile and donor and donor != row["power_profile_id"],
                 "Rp borrowing is mutually exclusive with direct Rp_W, never add both")
        ref = catalog["profiles"][donor]
        _require(isinstance(ref.get("basis"), str) and ref["basis"].strip() and
                 ref.get("boundary") == BOUNDARY and ref.get("state") == state,
                 "borrowed Residual requires a documented compatible boundary and state")
        target, source = _identity(row), _identity(ref)
        mismatch = [k for k in target if target[k] != source[k]]
        _require(not mismatch or grade == "sensitivity", "borrowed Residual equipment mismatch: " + ",".join(mismatch))
        value = ref.get("R_W")
    else:
        _require(grade == "sensitivity", "a matched scenario requires an explicit borrowed Residual profile")
        value = profile.get("Rp_W")
    _require(type(value) in (int,float) and math.isfinite(value) and value >= 0,
             f"missing or invalid active-host Rp_W: {row['host_id']}")
    return dict(Rp_W=value, rp_source=label, rp_grade=grade, rp_boundary=boundary, rp_state=state,
                borrow_profile=donor or "", donor_basis=ref["basis"] if donor else "",
                mismatched_fields="|".join(mismatch))


def _run(root, req, scenario):
    directory = root / TR
    entry = directory / "prototype/run.py"
    buf = json.dumps(req, ensure_ascii=False, allow_nan=False, sort_keys=True).encode("utf-8")
    scratch = REV / "site_evidence"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as td:
        out = Path(td) / "export"
        cmd = [sys.executable, "-E", "-s", "-B", "-X", "utf8", str(entry), "-", "--out", str(out),
               "--case-id", scenario]
        proc = subprocess.run(cmd, cwd=td, input=buf, capture_output=True)
        _require(proc.returncode == 0, "Training Step7 invocation: " + proc.stderr.decode("utf-8","replace"))
        reply = json.loads(proc.stdout)
        raw = dict(request=req, reply=reply, hosts=[], exit_code=proc.returncode,
                   request_sha256=_sha(buf), response_sha256=_sha(proc.stdout),
                   entry=str(entry), stderr=proc.stderr.decode("utf-8","replace"),
                   sources={p.relative_to(root).as_posix():_sha(p.read_bytes()) for sub in ("prototype","parameters")
                            for p in sorted((directory/sub).glob("*")) if p.is_file()})
        _require(reply["status"] == "scenario" and not reply.get("reason"),
                 "Training Step7 " + str(reply["status"]) + ": " + str(reply.get("reason") or reply.get("warning_codes")))
        _require(reply.get("program_version") == "Step7/revision-1" and
                 reply.get("parameter_version") == "Step7/eb61b7c2" and
                 all(r["effective_gpu"] == "F" and r["effective_cpu"] == "C1" and
                     r["gpu_limit"]["mode"] == "off" for r in reply["jobs"]),
                 "unexpected Training Step7 version or method")
        raw["hosts"] = _csv(out / "hosts.csv")
        raw["events"] = _csv(out / "event.csv")
        return raw


class Training:
    """One original series call per schedule. Reuse its physical host events within that day."""
    def __init__(self, biz, catalog, root=None):
        self.root = Path(root or os.environ.get("JOINTPOWER_ROOT", REV.parents[2])).resolve()
        self.m = m = biz["manifest"]
        self.start = _date(m["start"])
        self.end = _date(m["end"])
        self.base = self.start.replace(hour=0,minute=0,second=0)
        _require(self.start < self.end <= self.base + timedelta(days=1), "R1b only supports a single calendar day")
        self.hosts = {h["host_id"]:h for h in biz["hosts"]}
        self.jobs = {j["job_id"]:j for j in biz["training_jobs"]}
        _require(len(self.hosts) == len(biz["hosts"]) and len(self.jobs) == len(biz["training_jobs"]),
                 "duplicate job or host")
        self.edges = {self.start,self.end}
        self.issues = []
        self.events = []
        self.active = []
        self.spec = {}
        self.rp = {}
        self.raw = dict(status="not_called_empty", request=None, reply=None, hosts=[], events=[])
        if not self.jobs:
            _require(not biz["training_slots"] and all(x["state"] != "training" for x in biz["host_states"]),
                     "training states or allocations with no jobs")
            self.issues.append(dict(severity="info", code="NO_TRAINING_JOBS", scope=m["scenario_id"],
                                    reason="no active training, equipment metered by host_states.csv"))
            return
        frozen = {r["configuration"]:r for r in _csv(self.root / TR / "parameters/frozen.csv")}
        used = set()
        grouped = defaultdict(list)
        for slot in biz["training_slots"]:
            _require(slot["job_id"] in self.jobs and slot["host_id"] in self.hosts, "unknown job or host")
            grouped[slot["job_id"]].append(slot)
            used.add(slot["host_id"])
        jobs, deployments = [], []
        for jid, j in self.jobs.items():
            name = j["template_id"]
            _require(name in catalog["templates"], f"unsupported training template {name}")
            tmp = catalog["templates"][name]
            cfg = tmp["configuration"]
            actual = _n(j["allocated_gpus"], "allocated_gpus")
            _require(tmp["platform"] == PLATFORM and tmp["mode"] == "F+C1" and
                     tmp["hardware_support"] == "native" and tmp.get("basis") and j["template_source"] and
                     cfg in frozen and frozen[cfg]["platform"] == PLATFORM and
                     actual == _n(tmp["task_gpus"], "task_gpus") == int(frozen[cfg]["total_cards"]),
                     f"unsupported F+C1 template or allocation {name}")
            start, end = _date(j["start"]), _date(j["end"])
            _require(self.start <= start < end <= self.end and _date(j["submit"]) <= start,
                     f"{jid}: scope or submission time")
            origin = {}
            for key in ("source_nodes", "source_gpus_per_node", "sampled_duration_s"):
                origin[key] = _n(j[key], key) if j[key] else None
                _require(origin[key] is None or origin[key] > 0, f"invalid {key}")
                if origin[key] is None:
                    self.issues.append(dict(severity="warning",code="SOURCE_UNKNOWN",scope=jid,reason=key))
            for key, expected in (("source_nodes", int(frozen[cfg]["job_nodes"])), ("source_gpus_per_node",4)):
                _require(origin[key] in (None,expected), f"{jid}: {key} differs from native topology, no transfer")
            if origin["sampled_duration_s"] not in (None, int((end-start).total_seconds())):
                self.issues.append(dict(severity="info",code="SAMPLE_DURATION_DIFFERS",scope=jid,
                                        reason="use original occupied interval, not sampled_duration_s"))
            self.spec[jid] = dict(configuration=cfg, template_id=name, template_source=j["template_source"],
                                  allocated_gpus=actual, support=frozen[cfg]["restriction"], **origin)
            times = {start, end}
            mapped = []
            for v in grouped[jid]:
                a,b = _date(v["start"]),_date(v["end"])
                h = v["host_id"]
                _require(start <= a < b <= end, f"{jid}: slot outside execution time")
                _require(_identity(self.hosts[h]) == HARDWARE,
                         f"site={m['site_id']} host={h} unsupported Kestrel hardware or cooling={self.hosts[h]['cooling']}")
                self.rp[h] = _rp(self.hosts[h], catalog)
                times.update((a,b))
                mapped.append((h,_n(v["slot"],"slot"),a,b))
            self.edges.update(times)
            times = sorted(times)
            for a,b in zip(times, times[1:]):
                holders = defaultdict(list)
                for h, k, u, v in mapped:
                    if u <= a < v:
                        holders[h].append(k)
                _require(len(holders) == int(frozen[cfg]["job_nodes"]) and
                         all(sorted(cards) == [0,1,2,3] for cards in holders.values()),
                         f"{jid}: native training requires complete exclusive four-slot hosts")
                for h in sorted(holders):
                    self.active.append((h,jid,a,b))
                    deployments.append(dict(host=h, job=jid, start_s=self._sec(a), end_s=self._sec(b),
                                            state="active", exclusive=True, active=sorted(holders[h])))
            rp_values = {self.rp[h]["Rp_W"] for h,_,_,_ in mapped}
            _require(len(rp_values) == 1, f"{jid}: original M0 requires one uniform active Rp_W per job")
            basis = sorted({self.rp[h]["rp_source"] for h,_,_,_ in mapped})
            jobs.append(dict(job=jid, configuration=cfg, start_s=self._sec(start), end_s=self._sec(end),
                             age_s=0, gpu_mode="F", cpu_mode="C1",
                             scenario=dict(model="M0", basis=" | ".join(basis), cpu_domain=DOMAIN,
                                           Rp_W=next(iter(rp_values)))))
        # Check exclusive active hosts independently of the caller's global slot audit.
        host_states = [(r["host_id"],_date(r["start"]),_date(r["end"])) for r in biz["host_states"]
                       if r["state"] == "training"]
        cuts = sorted(self.edges | {t for _,a,b in host_states for t in (a,b)})
        for t in cuts[:-1]:
            expected = sorted(h for h,j,a,b in self.active if a<=t<b)
            actual = sorted(h for h,a,b in host_states if a<=t<b)
            _require(expected == actual and len(set(actual)) == len(actual), f"training ownership conflict at {t}")
        req = dict(op="series",platform=PLATFORM,midnight_date=self.base.date().isoformat(),utc_offset_min=480,
                   start_s=self._sec(self.start),end_s=self._sec(self.end),grid_s=900,
                   inventory=sorted(used),jobs=jobs,deployments=deployments)
        self.raw = _run(self.root, req, m["scenario_id"])
        self.raw["status"] = self.raw["reply"]["status"]
        self.raw["resolved_Rp"] = self.rp
        self.raw["templates"] = self.spec
        for code in self.raw["reply"]["warning_codes"]:
            self.issues.append(dict(severity="info" if code == "UNASSIGNED_INVENTORY" else "warning",
                                    code=code,scope=m["scenario_id"],reason="Training Step7 original warning",
                                    resolution="non-job periods use explicit host_states.csv" if
                                    code == "UNASSIGNED_INVENTORY" else "retained"))
        returned = set()
        for row in self.raw["hosts"]:
            h,j = row["host"],row["job"]
            a,b = (self.base + timedelta(seconds=int(row[k])) for k in ("start_s","end_s"))
            _require(row["case_id"] == m["scenario_id"] and row["active_slots"] == "0|1|2|3"
                     and row["exclusive"] == "true" and row["state"] == "active" and
                     row["gpu_branch"] == "F" and row["cpu_branch"] == "C1" and
                     row["configuration"] == self.spec[j]["configuration"], "unmatched Training output")
            w = {k:float(row[k]) for k in ("G_W","Cp_W","K_W","Rp_W","N_W")}
            _require(all(math.isfinite(x) and x>=0 for x in w.values()) and
                     abs(w["G_W"]+w["Cp_W"]-w["K_W"]) < 1e-8 and
                     abs(w["K_W"]+w["Rp_W"]-w["N_W"]) < 1e-8 and
                     abs(w["Rp_W"]-self.rp[h]["Rp_W"]) < 1e-8, "host M0 reconciliation error")
            self.events.append((a,b,h,j,w))
            returned.add((h,j,a,b))
        # A start or finish on an unrelated host can split every concurrent Step7 event.
        # Reconcile each elementary interval of the common clock, not the CSV row count.
        expected = {(h,j,l,u) for l,u in zip(cuts,cuts[1:])
                    for h,j,a,b in self.active if a <= l < b}
        observed = {(h,j,l,u) for l,u in zip(cuts,cuts[1:])
                    for h,j,a,b in returned if a <= l < b}
        _require(all(a in cuts and b in cuts and a < b for h,j,a,b in returned)
                 and len(returned) == len(self.events) and observed == expected and
                 sum((b-a).total_seconds() for h,j,a,b in returned) ==
                 sum((b-a).total_seconds() for h,j,a,b in self.active),
                 "Training Step7 physical output does not cover every allocation exactly once")

    def _sec(self,t):
        return int((t - self.base).total_seconds())

    def step(self, start, end):
        _require(self.start <= start < end <= self.end and start.utcoffset() == end.utcoffset() == TZ and
                 not start.microsecond and not end.microsecond and not any(start<t<end for t in self.edges),
                 "split at training event edges before train.step")
        dt = int((end-start).total_seconds())
        trace = []
        for a,b,h,j,w in self.events:
            if not a <= start < b:
                continue
            item = self.jobs[j]
            trace.append(dict(scenario_id=self.m["scenario_id"],site_id=self.m["site_id"],
                              job_id=j,host_id=h,**self.spec[j],**_identity(self.hosts[h]),
                              job_start=item["start"],job_end=item["end"],submit=item["submit"],
                              start=start.isoformat(),end=end.isoformat(),duration_s=dt,
                              age_s=int((start-_date(item["start"])).total_seconds()),
                              active_slots="0|1|2|3",active_gpus=4,active_train_host_s=dt,active_train_gpu_s=dt*4,
                              gpu_mode="F",cpu_mode="C1",cpu_domain=DOMAIN,residual_mode="replace_Rp",
                              G_W=w["G_W"],Cp_W=w["Cp_W"],N_W=w["N_W"],**self.rp[h],
                              train_gpu_kWh=w["G_W"]*dt/3600000,train_cp_kWh=w["Cp_W"]*dt/3600000,
                              train_rp_kWh=w["Rp_W"]*dt/3600000,host_kWh=w["N_W"]*dt/3600000))
        p = dict(train_gpu_kW=math.fsum(r["G_W"] for r in trace)/1000,
                 train_cp_kW=math.fsum(r["Cp_W"] for r in trace)/1000,
                 train_rp_kW=math.fsum(r["Rp_W"] for r in trace)/1000,
                 active_train_host_s=dt*len(trace),active_train_gpu_s=dt*4*len(trace))
        return p,trace,[]


def prepare(biz, catalog, root=None):
    return Training(biz, catalog, root)


def train(biz, catalog, start, end, root=None):
    """One-off use. For many periods call prepare once and then Training.step."""
    return prepare(biz, catalog, root).step(start, end)
