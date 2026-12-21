"""C2b. Offline, retrospective ORFEO route and time-split diagnostics.

One source family, seven hostnames and one UTC day. Only the frozen review input
is pinned. Revised eligibility and power are always recomputed from the windows.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from math import isfinite, fsum
from pathlib import Path
from statistics import mean, median

from common5 import R, out, pct, read, save, sha

DIR = Path("revision/orfeo/routes")
FILES = {"legacy": DIR / "legacy_windows.csv",
         "revised": Path("orfeo/windows.csv"),
         "split": DIR.parent / "mask/noon_split.csv"}
SUPPORT = DIR.parent / "mask/noon_support.csv"
TEMPLATE = DIR / "drift_sections.txt"
ANCHOR = "2e0a17e7bed198c0e5b4d20d99bf290e5723a36908db81ba6977a142aee4df46"
FIXED95 = "4fdd4663144295464f4afe931064c7dbb1e710297fa61dd2cd8b1edcec274f91"
START = datetime(2026, 3, 2, tzinfo=timezone.utc)
NOON, LAST_CPU = 43200, 9*3600+900
WIDTHS = (60, 900)
ROUTES = ("direct_NGC", "split_NGC", "direct_NG", "direct_NG_matched")
METHODS = {"mean": mean, "median": median}
HOSTS = tuple(sorted(r["host_id"] for r in read("orfeo/hosts.csv")))


def digest(keys):
    return sha256("".join(k+"\n" for k in sorted(keys)).encode()).hexdigest()


def close(a, b, tol=1e-6):
    assert isfinite(a) and isfinite(b) and abs(a-b) <= tol, (a,b,tol)


def read_data(name):
    result = {}
    for row in read(FILES[name]):
        if row["source_id"] == "O5P":
            assert row["session_id"] != "UTC0302"
            continue
        assert (row["source_id"], row["family_id"], row["session_id"]) == ("O5N","ORFEO","UTC0302")
        h, key, width = row["host_id"], row["window_id"], int(row["duration_s"])
        t, u = (datetime.fromisoformat(row[i+"_utc"]) for i in ("start","end"))
        second = int((t - START).total_seconds())
        assert h in HOSTS and width in WIDTHS and 0 <= second < 86400 and second%width == 0
        assert t == START + timedelta(seconds=second) and (u-t).total_seconds() == width
        assert key == f"{h}_{width}_{second}" and key not in result
        r = dict(id=key, h=h, w=width, t=second, end=second+width, utc=t.isoformat())
        for m in ("NG","NGC"):
            valid, cov = float(row[f"valid_{m}_s"]), float(row[f"coverage_{m}"])
            close(valid, cov*width, 1e-7)
            assert 0 <= valid <= width + 1e-7
            r[m], r[m+"_s"] = cov, valid
            if not valid:
                continue
            for x in "NGCBR" if m == "NGC" else "NGB":
                r[x+m] = float(row[x+"_"+m+"_W"])
                assert isfinite(r[x+m])
            close(r["B"+m], r["N"+m] - r["G"+m])
            if m == "NGC":
                close(r["BNGC"], r["CNGC"] + r["RNGC"])
                assert second % 10800 < 900
        assert r["NGC"] <= r["NG"]+1e-12
        result[key] = r
    assert len(set(HOSTS)) == len(HOSTS) == 7
    assert len(result) == sum(86400//w for w in WIDTHS)*len(HOSTS)
    return result


def eligible(x, mask, gate):
    return x[mask] + 1e-12 >= gate/100


def select(rows, route, budget, gate, common=None):
    # Comparing masks on the very same training IDs is a separate control.
    mask = "NG" if route.startswith("direct_NG") and route!="direct_NGC" else "NGC"
    choose = "NGC" if route == "direct_NG_matched" else mask
    candidates = [x for x in rows if x["end"] <= NOON and eligible(x,choose,gate)
                  and (common is None or eligible(common[x["id"]],choose,gate))]
    assert all(eligible(x,mask,gate) for x in candidates)
    if budget.startswith("first_"):
        n = int(budget.split("_")[-1])
        train = candidates[:n] if len(candidates)>=n else []
    elif budget == "to0915":
        train = [x for x in candidates if x["end"] <= LAST_CPU]
    elif budget == "drop_last":
        train = candidates[:-1] if route == "direct_NG" else candidates
    elif budget.startswith("count_"):
        # Same per-host n as NGC. Change the calendar distribution of the NG observations only.
        n = sum(x["end"]<=NOON and eligible(x,"NGC",gate) for x in rows)
        pool = [x for x in candidates if not budget.endswith("0915") or x["end"]<=LAST_CPU]
        train = []
        if n and len(pool)>=n:
            if budget.startswith("count_recent"):
                train = pool[-n:]
            elif budget == "count_first":
                train = pool[:n]
            else:
                train = [pool[round(i*(len(pool)-1)/(n-1))] for i in range(n)] if n>1 else pool[:1]
    else:
        assert budget == "all"
        train = candidates
    assert len({x["id"] for x in train}) == len(train)
    return mask, train, len(candidates)


def stats(err):
    # (window key, signed error, common NGC test seconds)
    worst = max(err,key=lambda e:abs(e[1]))
    total = fsum(e[2] for e in err)
    return dict(MAE_W=mean(abs(e[1]) for e in err),bias_W=mean(e[1] for e in err),
                P90_W=pct([abs(e[1]) for e in err]),max_AE_W=abs(worst[1]),worst_id=worst[0],
                time_MAE_W=fsum(abs(e[1])*e[2] for e in err)/total,
                time_bias_W=fsum(e[1]*e[2] for e in err)/total)


def summary(hrows, errors):
    train = [k for r in hrows for k in r["_train"]]
    test = [k for r in hrows for k in r["_test"]]
    failed = [r["host_id"] for r in hrows if r["refusal"]]
    base = dict(hosts_requested=len(hrows), hosts_scored=len(hrows)-len(failed),refused_hosts=" ".join(failed),
                train_n=len(train),test_n=len(test),train_sha256=digest(train),test_sha256=digest(test),
                train_s=fsum(r["train_s"] for r in hrows),test_s=fsum(r["test_s"] for r in hrows))
    if not failed:
        base.update(min_span_s=min(r["span_s"] for r in hrows),max_span_s=max(r["span_s"] for r in hrows),
                    host_MAE_W=mean(r["MAE_W"] for r in hrows),host_bias_W=mean(r["bias_W"] for r in hrows),
                    **stats([e for r in hrows for e in errors[r["points_id"]]]))
    return base


class Study:
    def __init__(self):
        self.data = {v:read_data(v) for v in FILES}
        self.parts = defaultdict(list)
        for v, data in self.data.items():
            for r in data.values():
                self.parts[v,r["w"],r["h"]].append(r)
        for rows in self.parts.values():
            rows.sort(key=lambda r:r["t"])
        self.summaries, self.hosts, self.support, self.points = [], [], [], []
        self.loo, self.effects, self.keys, self.identity = [], [], [], []
        self.sets, self.scores, self.errors = {}, {}, {}

    def sample(self, keys):
        if keys not in self.sets:
            tag = f"U{len(self.sets):04}"
            self.sets[keys] = tag
            self.support.extend(dict(set_id=tag,rank=i,window_id=k) for i,k in enumerate(keys,1))
        return self.sets[keys]

    def run_one(self, name, w, route, method, *, source, target, train_pct=95, test_pct=95,
                budget="all", require_train="", require_test="", leave_one=False):
        # Source and target are separate only for the common-key change decomposition.
        fn = METHODS[method]
        spec = dict(case=name,width_s=w,route=route,method=method,
                    train_version=source,test_version=target,train_pct=train_pct,test_pct=test_pct,
                    budget=budget,train_also_pass=require_train,test_also_pass=require_test)
        each = []
        for h in HOSTS:
            mask, train, avail = select(self.parts[source,w,h],route,budget,train_pct,
                                        self.data.get(require_train))
            test = [x for x in self.parts[target,w,h] if x["t"]>=NOON and eligible(x,"NGC",test_pct)
                    and (not require_test or eligible(self.data[require_test][x["id"]],"NGC",test_pct))]
            tkey, qkey = tuple(x["id"] for x in train), tuple(x["id"] for x in test)
            assert not set(tkey).intersection(qkey)
            r = dict(spec,host_id=h,train_mask=mask,train_available=avail,
                     train_n=len(train),test_n=len(test),train_set=self.sample(tkey),test_set=self.sample(qkey),
                     train_s=fsum(x[mask+"_s"] for x in train),test_s=fsum(x["NGC_s"] for x in test),
                     refusal="" if train and test else "insufficient training budget" if not train else "no test")
            if train:
                r.update(first_train_s=train[0]["t"],last_train_end_s=train[-1]["end"],
                         span_s=train[-1]["end"]-train[0]["t"])
            if test:
                r["first_test_s"] = test[0]["t"]
            if not r["refusal"]:
                r["gap_s"] = r["first_test_s"]-r["last_train_end_s"]
                assert r["gap_s"]>=0
                estimate = fn(x["B"+mask] for x in train)
                if route=="split_NGC":
                    r["C_hat_W"],r["R_hat_W"] = (fn(x[c+"NGC"] for x in train) for c in ("C","R"))
                    if method=="mean":
                        close(estimate, r["C_hat_W"]+r["R_hat_W"])
                        self.identity.append(abs(estimate-r["C_hat_W"]-r["R_hat_W"]))
                    estimate = r["C_hat_W"]+r["R_hat_W"]
                r["B_hat_W"] = estimate
                signature = (qkey,target,estimate)
                if signature not in self.scores:
                    pid = f"E{len(self.scores):05}"
                    self.scores[signature] = pid
                    seq = [(x["id"],estimate-x["BNGC"],x["NGC_s"]) for x in test]
                    self.errors[pid] = seq
                    self.points.extend(dict(points_id=pid,window_id=x["id"],test_version=target,
                        valid_s=x["NGC_s"],B_NGC_W=x["BNGC"],B_hat_W=estimate,
                        signed_W=e[1],AE_W=abs(e[1])) for x,e in zip(test,seq))
                r["points_id"] = self.scores[signature]
                r.update(stats(self.errors[r["points_id"]]))
            self.hosts.append(r)
            each.append(dict(r,_train=tkey,_test=qkey))
        allhosts = dict(spec,**summary(each,self.errors))
        self.summaries.append(allhosts)
        if leave_one:
            for h in HOSTS:
                sub = [x for x in each if x["host_id"]!=h]
                self.loo.append(dict(spec,omitted=h,**summary(sub,self.errors)))
        return allhosts

    def main_trials(self):
        for v in FILES:
            for w in WIDTHS:
                for route in ROUTES:
                    for method in METHODS:
                        for gate in (90,95,99):
                            self.run_one("fixed95",w,route,method,source=v,target=v,
                                         train_pct=gate,leave_one=gate==95)
                            self.run_one("both",w,route,method,source=v,target=v,
                                         train_pct=gate,test_pct=gate)
                        for budget in ("first_1","first_3","first_5","to0915","drop_last"):
                            self.run_one("history",w,route,method,source=v,target=v,budget=budget)
                        if route=="direct_NG":
                            for budget in ("count_first","count_recent","count_spread",
                                           "count_recent0915","count_spread0915"):
                                self.run_one("history",w,route,method,source=v,target=v,budget=budget)

    def transitions(self):
        for a,b in (("legacy","revised"),("revised","split")):
            for w in WIDTHS:
                for route in ROUTES:
                    for method in METHODS:
                        stages = []
                        # Fix test keys to the two versions' intersection throughout.
                        for tag,train,test,also in (("old",a,a,""),("label",a,b,""),("remove",a,b,b),
                                                   ("train_values",b,b,a),("new",b,b,"")):
                            case = a+"_"+b+"_"+tag
                            stages.append(self.run_one(case,w,route,method,source=train,target=test,
                                require_train=also, require_test=b if test==a else a))
                        assert len({s["test_sha256"] for s in stages}) == 1
                        assert stages[0]["train_sha256"] == stages[1]["train_sha256"]
                        assert stages[2]["train_sha256"] == stages[3]["train_sha256"]
                        row = dict(from_version=a,to_version=b,width_s=w,route=route,method=method,
                            common_test=stages[0]["test_n"],test_sha256=stages[0]["test_sha256"],
                            old_train=stages[0]["train_n"],common_train=stages[2]["train_n"],
                            new_train=stages[4]["train_n"])
                        if all("host_MAE_W" in t for t in stages):
                            x = [t["host_MAE_W"] for t in stages]
                            delta = [y-z for y,z in zip(x[1:],x)]
                            close(sum(delta), x[-1]-x[0])
                            row.update(old_host_MAE_W=x[0],test_value_effect_W=delta[0],
                                       drop_train_effect_W=delta[1],train_value_effect_W=delta[2],
                                       add_train_effect_W=delta[3],new_host_MAE_W=x[4],
                                       total_delta_W=x[4]-x[0])
                        else:
                            row["refusal"]="unavailable host, see hosts.csv"
                        self.effects.append(row)
        # Preserve every accepted training and test key at 95%, including unilateral changes.
        for k,x in sorted(self.data["legacy"].items()):
            train = x["end"]<=NOON
            for m in ("NGC","NG") if train else ("NGC",):
                rows = [v[k] for v in self.data.values()]
                keep = [eligible(r,m,95) for r in rows]
                if not any(keep):
                    continue
                record = dict(window_id=k,host_id=x["h"],width_s=x["w"],start_utc=x["utc"],
                              phase="train" if train else "test",mask=m)
                for name,r,ok in zip(FILES,rows,keep):
                    record[name+"_pass"] = ok
                    record[name+"_s"] = r[m+"_s"]
                    record[name+"_B_W"] = r.get("B"+m,"")
                for i,name in enumerate(("mask","noon")):
                    ia,ib = keep[i:i+2]
                    record[name+"_key"] = "both" if ia and ib else "entered" if ib else "exited" if ia else "neither"
                    if ia and ib:
                        record[name+"_delta_B_W"] = rows[i+1]["B"+m]-rows[i]["B"+m]
                self.keys.append(record)

    def select_row(self, variant="legacy",route="direct_NGC",method="mean",w=60,gate=95,
                   budget="all",omitted="",both=False):
        case = "both" if both else "fixed95" if budget=="all" else "history"
        rows = self.loo if omitted else self.summaries
        target = (variant,case,route,method,w,gate,budget,omitted)
        found = [r for r in rows if (r["train_version"],r["case"],r["route"],r["method"],
                 r["width_s"],r["train_pct"],r["budget"],r.get("omitted","")) == target]
        assert len(found)==1,target
        return found[0]

    def verify_legacy(self):
        # These are frozen review checks, never inputs to prediction or restrictions on new gates.
        get=self.select_row
        for gate,cn,gn,cm,gm in ((90,419,5032,16.35499,17.58783),
                                  (95,406,4882,15.60926,14.26132),
                                  (99,404,4877,15.95207,14.29344)):
            for route,n,mae in (("direct_NGC",cn,cm),("split_NGC",cn,cm),("direct_NG",gn,gm)):
                x=get(route=route,gate=gate)
                assert x["train_n"]==n and x["test_n"]==416 and x["test_sha256"]==FIXED95
                close(x["host_MAE_W"],mae,5e-6)
        for route,p90,mae in (("direct_NGC",34.95,13.732),("direct_NG",39.36,13.781)):
            close(get(route=route)["P90_W"],p90,.005)
            close(get(route=route,omitted="gpu002")["host_MAE_W"],mae,.0005)
        for route,mae in (("direct_NGC",11.823),("split_NGC",12.029)):
            close(get(route=route,method="median",omitted="dgx003")["host_MAE_W"],mae,.0005)
        for budget,n,mae in (("to0915",3728,15.518),("drop_last",4875,14.258)):
            y=get(route="direct_NG",budget=budget)
            close(y["host_MAE_W"],mae,.0005)
            assert y["train_n"]==n

    def deliver(self):
        self.verify_legacy()
        tables = dict(summary=self.summaries,hosts=self.hosts,points=self.points,support=self.support,
                      leave_host=self.loo,effects=self.effects,keys95=self.keys)
        for name,rows in tables.items():
            out(DIR/(name+".csv"),rows)
        check = dict(status="PASS",usage="X only",source="O5N UTC0302",hosts=list(HOSTS),
                     inputs={v.as_posix():sha(v) for v in [*FILES.values(),SUPPORT,TEMPLATE,Path("orfeo/hosts.csv")]},
                     script_sha=sha("src/route5r.py"),rows={k:len(v) for k,v in tables.items()},
                     versions={v:{str(w):{k:self.select_row(v,w=w)[k] for k in
                         ("train_n","test_n","train_sha256","test_sha256")} for w in WIDTHS} for v in FILES},
                     identity_fits=len(self.identity),mean_identity_max_gap_W=max(self.identity),
                     rejections=sum(bool(r["refusal"]) for r in self.hosts))
        save(DIR/"README.md", self.report())
        save("orfeo/drift.md", self.drift_note() + (R/TEMPLATE).read_text(encoding="utf8"))
        save(DIR/"check.json",check)
        print("C2b",check["status"],check["rows"])

    def support_note(self):
        rows = [r for r in read(SUPPORT) if r["duration_s"]=="60" and r["train_mask"]=="NG"
                and r["test_mask"]=="NGC"]
        counts = {}
        for method in ("whole_day","drop_last_NG","split_raw"):
            group = [r for r in rows if r["method"]==method]
            assert len(group)==len(HOSTS)*4
            assert {(x["host_id"],x["channel"]) for x in group}=={(h,k) for h in HOSTS for k in ("N","G","C0","C1")}
            counts[method] = {k:sum(int(r[k]) for r in group)
                              for k in ("shared_raw_n","train_outside","test_outside")}
        assert not any(counts["split_raw"].values())
        return (f"NG 训练、NGC 测试的分钟方案中，整日插值跨训练与测试共享 "
                f"{counts['whole_day']['shared_raw_n']} 个原始读数键（按主机、通道、时刻区分）。"
                f"删去每机最后一个合格 NG 训练分钟后，共享数为 {counts['drop_last_NG']['shared_raw_n']}，"
                f"但测试仍使用 {counts['drop_last_NG']['test_outside']} 个正午前的原始读数。"
                "先切分原始支撑再插值后，共享和跨界读数均为零。")

    def drift_note(self):
        get=self.select_row
        a,b=get("revised"),get("revised","direct_NG")
        c,d=get("split"),get("split","direct_NG")
        diff=get("revised",method="median")["host_MAE_W"]-get("revised","split_NGC","median")["host_MAE_W"]
        return f"""# ORFEO 单日跨时段诊断

**核心结果。** 在 2026 年 3 月 2 日 UTC 后半日的 {a['test_n']} 个共同分钟窗上，两条路线用同一批 {a['train_n']} 个早窗取均值，七机等权 MAE 均为 {a['host_MAE_W']:.2f} W。直接法扩至 {b['train_n']} 个 NG 早窗后降为 {b['host_MAE_W']:.2f} W，按窗 P90 却从 {a['P90_W']:.2f} 升至 {b['P90_W']:.2f} W。剔除 gpu002 即失去总体均值优势。同窗分项中位数较直接中位数低 {diff:.2f} W，剔除 dgx003 后反转。多采封装可解释剩余项，尚无充分证据确认任一路线跨机精度更好。

**修订口径。** 下文按修订整日插值统计。{self.support_note()}该方案在 {c['test_n']} 个共同分钟窗上，同窗均值及扩充均值的 MAE 分别为 {c['host_MAE_W']:.5f} 和 {d['host_MAE_W']:.5f} W。详见 [原始支撑](../revision/orfeo/mask/noon_support.csv) 与 [旧新键、门槛、删机和预算比较](../revision/orfeo/routes/README.md)。

"""

    def report(self):
        get = self.select_row
        x = get("revised")
        y = get("revised","direct_NG")
        old, split = get(),get("split")
        med = get("revised",method="median")
        cm = get("revised","split_NGC","median")
        same_ids = get("revised","direct_NG_matched")
        assert same_ids["train_sha256"]==x["train_sha256"]
        def val(row, field="host_MAE_W", places=5):
            return f"{row[field]:z.{places}f}" if field in row else "缺证"
        def table(header, rows):
            return "\n".join(["|"+"|".join(map(str,row))+"|" for row in
                            [header,["---"]*len(header),*rows]])
        gates, main, controls, deletion, noon, hours, comparison, per_host = [], [], [], [], [], [], [], []
        for version in FILES:
            for gate in (90,95,99):
                a,b = (get(version,route,gate=gate) for route in ("direct_NGC","direct_NG"))
                c,d = (get(version,route,gate=gate,both=True) for route in ("direct_NGC","direct_NG"))
                gates.append([version,gate,a["train_n"],b["train_n"],a["test_n"],val(a),val(b),c["test_n"],val(c),val(d)])
            for w in WIDTHS:
                a,b,c = (get(version,route,w=w) for route in ("direct_NGC","direct_NG","direct_NG_matched"))
                z = get(version,"direct_NG",w=w,budget="drop_last")
                noon.append([version,w,a["test_n"],a["train_n"],val(a,places=8),val(c,places=8),b["train_n"],
                             val(b,places=8),z["train_n"],val(z,places=8)])
        for r in self.effects:
            if r["method"]=="mean" and r["route"] in ("direct_NGC","direct_NG"):
                comparison.append([r["from_version"]+"→"+r["to_version"],r["width_s"],r["route"],r["common_test"]]+
                    [val(r,k,9) for k in ("test_value_effect_W","drop_train_effect_W","train_value_effect_W",
                                          "add_train_effect_W","total_delta_W")])
        for method in METHODS:
            for route in ROUTES:
                r=get("revised",route,method)
                main.append([route,method,r["train_n"],round(r["train_s"],3),r["test_n"]]+
                            [val(r,k,4) for k in ("host_MAE_W","MAE_W","time_MAE_W","bias_W","P90_W","max_AE_W")])
        for budget in ("first_1","first_3","first_5","to0915","drop_last","all"):
            a,b = (get("revised",route,budget=budget) for route in ("direct_NGC","direct_NG"))
            c,d,e = (get("revised",route,"median",budget=budget) for route in ROUTES[:3])
            controls.append([budget,a["train_n"],b["train_n"],val(a),val(b),val(c),val(d),val(e)])
        for budget in ("count_first","count_recent0915","count_spread0915","count_recent","count_spread"):
            a,b = (get("revised","direct_NG",method,budget=budget) for method in METHODS)
            hours.append([budget,a["train_n"],round(a["train_s"],2),a["min_span_s"],a["max_span_s"],val(a),val(b)])
        for h in HOSTS:
            methods = (("direct_NGC","mean"),("direct_NG","mean"),("direct_NGC","median"),("split_NGC","median"))
            deletion.append([h]+[val(get("revised",route,method,omitted=h)) for route,method in methods])
            xs = [r for r in self.hosts if r["host_id"]==h and r["train_version"]=="revised" and r["case"]=="fixed95"
                  and r["train_pct"]==95 and r["width_s"]==60]
            by_method={(r["route"],r["method"]):r for r in xs}
            per_host.append([h, xs[0]["test_n"]]+[val(by_method[p],"MAE_W") for p in methods])
        return f"""# C2b　ORFEO 同日留出与路线稳健性

**结论。** 在 2026 年 3 月 2 日 UTC 的同一批 {x['test_n']} 个达门测试分钟上，直接均值与分项均值在相同支撑下的主机等权 MAE 均为 {val(x)} W。前者扩至 {y['train_n']} 个 NG 早窗后变为 {val(y)} W，但按窗 P90 从 {val(x,'P90_W',2)} 增至 {val(y,'P90_W',2)} W。剔除 gpu002 或把训练覆盖门降到 90% 时，扩充数据的优势反转。分项中位数也受单机影响。没有充分证据选定精度更优的跨机路线。

只考察一个来源族、七个主机名及一个自然日。主机名和硬件身份的对应关系、IPMI 边界、部署、时钟及任务状态仍有限制。分析属于 X 级时间漂移诊断，禁止用其填充正式标定、未知服务器参数或真实调节量。论文 O5P 的八点不参与。900 s 与 60 s 涵盖相同日期，不叠加计数。

## 1　样本与误差

取 O5N、UTC0302。逐机用截至正午的合格早窗估计常量，预测从正午起的后续窗。每窗同权，直接均值与分项均值满足 mean(B)=mean(C)+mean(R)。中位数分别用 median(B) 和 median(C)+median(R)。测试一律以 N、G 及两个封装交集上的 B_NGC_W 为目标，不用测试窗拟合。未测 CPU 时段不补零。主门 95%，另查 90%、99%。每个达门判断容许 10⁻¹² 覆盖率舍入差。功率重算容差为 10⁻⁶ W，不代表仪器精度。

下表为修订整日插值、95% 门、60 s。direct_NGC 与 split_NGC 同窗同权。direct_NG 可使用仅有 N、G 的早窗。direct_NG_matched 取与 direct_NGC 相同的早窗键，仅把训练值换为 B_NG_W。有效秒按主机累加。主指标先算各机 MAE 再等权，按窗统计量汇总全部测试窗。时权 MAE 按测试共同秒数加权。偏差为估计减观测，P90 对绝差按 0.9×(n−1) 线性插值。功率单位均为 W。

{table(["训练路线","算子","训练窗","有效秒","测试窗","机均 MAE","窗均 MAE","时权 MAE","窗偏差","窗 P90","最大绝差"],main)}

## 2　时间掩码与正午隔离

legacy 为公开锚点 [344c810](https://github.com/LiYing-98/computational_load_to_power/tree/344c8104643bf93fe443bdf3137b8827fc6fd7c7/Node/step5) 旧窗，revised 为剔除 Sum 约束后的新窗，split 在新口径下先分割原始采样再插值。旧版 95% 留出分钟键哈希为 `{old['test_sha256']}`，修订版为 `{x['test_sha256']}`，先切分版为 `{split['test_sha256']}`。按 window_id 升序排列，每键末尾附 LF，拼接后 UTF-8 编码取 SHA-256。主机、时间、原新达门与标签见 [keys95.csv](keys95.csv)，按 phase=test 和 width_s=60 筛选。

{table(["版本","秒","测试窗","NGC 训练窗","NGC 均值","同键 NG 均值","NG 训练窗","NG 均值","删末后训练窗","删末后 NG 均值"],noon)}

{self.support_note()}在 95% 门下，先切分相对修订整日插值的同窗均值与扩充均值 MAE 分别变化 {split['host_MAE_W']-x['host_MAE_W']:+.6f} W 和 {get("split","direct_NG")['host_MAE_W']-y['host_MAE_W']:+.6f} W。99% 门下重筛两侧，切分后的 NG 早窗从 {get("revised","direct_NG",gate=99)['train_n']} 降至 {get("split","direct_NG",gate=99)['train_n']}，三路测试窗从 {get("revised",gate=99,both=True)['test_n']} 降至 {get("split",gate=99,both=True)['test_n']}。

删末每机去掉一个合格 NG 早窗，60 s 下为最后一个合格分钟，900 s 单列作长窗敏感性。按窗键划分只约束名义时间，先切分版另分隔原始读数。是否共享原始插值支撑由 [C2a 采样审计](../mask/) 判断。上表按各版本自身达门键，下表固定两版本的共同测试键。若一版单独达门，其差异保留在 keys95.csv 中，禁止用另一版标签补齐。

{table(["版本","秒","均值路线","共同测试","换测试标签","删退出早窗","换早窗值","加新增早窗","总差"],comparison)}

共同测试键上的主机等权 MAE 按“前版训练及标签 → 换后版测试标签 → 训练缩至两版共同键 → 改用后版训练值 → 纳入后版全部早窗”依次分解，正值为误差上升。这是按指定顺序进行的描述性分解，各项不作因果归因。均值与中位数、两种尺度的完整结果见 [effects.csv](effects.csv)。

## 3　训练门与单机影响

下表为 60 s 直接均值的主机等权 MAE。左侧固定本版 95% 测试窗，仅改训练门。右侧以同一门重筛两侧，测试对象可变。七机权重不因窗数变化而变。旧版训练门对照及删机、截断等结果已独立对照任务书中的显示精度，未据此限制新版窗数。

{table(["版本","门 %","NGC 早窗","NG 早窗","固定测试","固定 NGC","固定 NG","重筛测试","重筛 NGC","重筛 NG"],gates)}

各机明细与逐一剔除结果如下。每机只以本机历史拟合。剔除一台是对其余六台重新等权，不能当作预测这台主机的外部验证。

{table(["主机","留出分钟","同窗均值","扩充均值","同窗直接中位数","同窗分项中位数"],per_host)}

{table(["剔除","同窗均值","扩充均值","同窗直接中位数","同窗分项中位数"],deletion)}

gpu002 的均值改善超过七机净改善之和，去掉它后其余六机约为 {val(get("revised",omitted="gpu002"),places=3)} → {val(get("revised","direct_NG",omitted="gpu002"),places=3)} W。同窗中位数从 {val(med,places=3)} 到 {val(cm,places=3)} W，去掉 dgx003 则为 {val(get("revised",method="median",omitted="dgx003"),places=3)} → {val(get("revised","split_NGC","median",omitted="dgx003"),places=3)} W。两项排序都依赖少数主机。

## 4　预算、样本构成与新近程度

first 取各自最早的若干合格窗，to0915 要求早窗结束不晚于 UTC 09:15，drop_last 只扣去 NG 的每机最后一个合格早窗。95% 门的 60 s 结果如下。900 s 的 NGC 每机最多四个早窗，五窗方案因预算不足拒答，见 [逐机记录](hosts.csv) 的 refusal 字段。任何主机无法评分时不提供该组合的七机主指标。

{table(["早窗选择","NGC 数","NG 数","同窗均值","扩充均值","同窗直接中位数","同窗分项中位数","NG 中位数"],controls)}

只换掩码而保持 {x['train_n']} 个相同早窗键，直接均值 MAE 从 {val(x,places=7)} 到 {val(same_ids,places=7)} W。另将每台 NG 的训练窗数固定为该台 NGC 的达门数，比较最早、最近和分散抽取。spread 按合格窗序号在首末之间等距取最近整数，后缀 0915 表示先截至 09:15。每机实际跨时为末个训练窗终点减首窗起点，包括中间缺口。

{table(["固定计数样本","总窗数","有效秒","最短跨时 s","最长跨时 s","均值 MAE","中位数 MAE"],hours)}

固定计数后，把分散抽取的末端延至正午有利于本日均值法，仅取最临近正午的一段却会放大误差。扩充训练同时改变了时间分布和样本构成。不能将改善归因于窗数增加或最近数据必然更好。只需估计 B 时，先采 N 与全卡 G 所需通道较少。需要解释封装贡献和 R 时仍需同步采集 C。两条路线均须另行跨日、跨机及同工况验证。

## 5　复核入口

在阶段根目录运行 `python -B -X utf8 src/route5r.py`，再运行 `python -B -X utf8 -m unittest discover -s tests -p test_route5r.py -v`。只读 [审查版窗表](legacy_windows.csv)、[新窗表](../../../orfeo/windows.csv)、[先切分版](../mask/noon_split.csv)、[主机表](../../../orfeo/hosts.csv)、[跨界读数](../mask/noon_support.csv) 与手写章节模板 drift_sections.txt，并更新 [分析页](../../../orfeo/drift.md)。此程序只复算派生窗，原始遥测重建见 C2a。

- [汇总](summary.csv) 中 fixed95 固定本版 95% 测试窗，both 同门重筛，history 变化早窗预算，版本对照各阶段以版本名和变更步骤标示。主键由 case、width_s、route、method、train_version、test_version、train_pct、test_pct 和 budget 组成。[删机](leave_host.csv) 加 omitted。
- [逐机](hosts.csv) 在相同主键上加 host_id。train_set、test_set 回查 [键字典](support.csv) 的 set_id，按 rank 为时间序。points_id 对应 [逐窗预测](points.csv)，相同测试版本、测试键序列和预测值的误差记录仅存一次。各版本取对应原窗的有效秒，统计均用未取整值。相同窗反复用于敏感性，不能累计为独立样本。
- [校验](check.json) 给出文件版本、键摘要与算术闭合。主表包含每个主机和时间尺度。样本统计空白表示证据不足。全部方法均不产生正式交接资格。
"""


def main():
    if not __debug__:
        raise RuntimeError("enable assertions")
    assert sha(FILES["legacy"]) == ANCHOR
    study=Study()
    study.main_trials()
    study.transitions()
    study.deliver()


if __name__=="__main__":
    main()

