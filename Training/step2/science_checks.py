"""公开版汇总表交叉复核。只读本地 CSV，不访问原始日志或网络。"""
import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def near(value, expected, label, tolerance=1e-6):
    if not math.isclose(value, float(expected), abs_tol=tolerance, rel_tol=0.0):
        raise ValueError(f"{label}: {value!r} != {expected!r}")


def rows(root, name):
    with (root / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def unique(records, key):
    result = {}
    for row in records:
        k = key(row)
        require(k not in result, f"重复记录 {k}")
        result[k] = row
    return result


def power_check(root, jobs):
    # 从电量与有效秒数反推功率。跨机总量与每节点均摊量单独核对。
    groups = defaultdict(list)
    watts = {}
    for run, job in jobs.items():
        n, seconds = int(job["n"]), float(job["valid_s"])
        require(job["eligible"] == "True" and seconds >= .95 * float(job["span_s"]), "主窗覆盖不足")
        near(seconds / float(job["span_s"]), job["coverage"], "覆盖率")
        watts[run] = float(job["group_kWh"]) * 3_600_000 / (n * seconds)
        for column, factor in (("mean_W", 1), ("group_W", n), ("per_card_W", .25)):
            near(watts[run] * factor, job[column], column)
        near(float(job["node_kWh"]) * n, job["group_kWh"], "电量边界")
        if job["task"] == "LoRA":
            groups[n].append(run)
    require(len(jobs) == 46 and {n:len(v) for n,v in groups.items()} == {2:5,4:5,8:6,16:5},
            "作业总体或 LoRA 节点分组有变")
    means = {n:statistics.mean(watts[i] for i in runs) for n,runs in groups.items()}
    delta = means[16] - means[2]
    near(delta, -221.5592072076, "8 到 64 卡，全窗每节点均摊功率差")
    states = defaultdict(dict)
    for r in rows(root, "nlr/states"):
        run = r["run_id"]
        if r["window_kind"] != "full" or run not in jobs or jobs[run]["task"] != "LoRA":
            continue
        state = states[run, r["rule_id"]]
        label = r["label"]
        require(label not in state, "状态重复")
        seconds = float(jobs[run]["valid_s"])
        share = float(r["valid_s"]) / seconds
        contribution = float(r["energy_kWh"]) * 3_600_000 / seconds
        near(share, r["time_share"], "状态时间占比")
        near(contribution, r["mean_contribution_W"], "状态功率贡献")
        state[label] = share, contribution
    for run in sum(groups.values(), []):
        for rule in ("fixed", "relative", "position"):
            part = states[run, rule]
            require(len(part) == 3, "状态缺失")
            near(math.fsum(x for x, _ in part.values()), 1, "状态时间和")
            near(math.fsum(x for _, x in part.values()), watts[run], "状态总功率")

    def aggregate(ids, rule):
        # 每个作业先折算成时间占比和瓦数贡献，再对作业等权。
        pairs = defaultdict(list)
        for run in ids:
            for label, value in states[run, rule.split("_")[0]].items():
                k = "other" if rule.endswith("_binary") and label != "deep" else label
                pairs[k].append(value)
        return {k:tuple(math.fsum(c) / len(ids) for c in zip(*values)) for k,values in pairs.items()}

    decompositions = {}
    for r in rows(root, "results/closure"):
        if (r["left"], r["right"], r["window_kind"], r["weighting"]) != ("LoRA-02","LoRA-16","full","job"):
            continue
        rule = r["rule_id"]
        require(rule not in decompositions, "分解结果重复")
        a, b = aggregate(groups[2], rule), aggregate(groups[16], rule)
        require(set(a) == set(b), "状态标签不一致")
        # 用两组互换占比后的功率，独立求出对称水平项与时占项。
        both = cross = missing = 0.0
        for k, (u, x) in a.items():
            v, y = b[k]
            if u and v:
                both += y - x
                cross += u*y/v - v*x/u
            else:
                missing += y - x
        result = {"sum_power_effect_W":(both + cross)/2,
                  "sum_time_effect_W":(both - cross)/2, "sum_undivided_W":missing}
        for col, value in result.items():
            near(value, r[col], col)
        near(delta, r["delta_W"], "全窗对照")
        near(math.fsum(result.values()), delta, "分解闭合")
        near(float(r["residual_W"]), 0, "原表闭合")
        decompositions[rule] = result
    require(set(decompositions) == {"fixed","relative","position","fixed_binary","relative_binary"}, "分解口径不齐")
    return {"jobs":21, "endpoint_jobs":[5,5], "gpu_count_to_mean_per_node_W":{str(4*n):means[n] for n in sorted(means)},
            "delta_per_node_W":delta, "decompositions":decompositions,
            "scope":"21 个 LoRA 作业按作业等权，端点各 5 个。跨机条件对齐后每节点四卡均摊。规模与全局批量等共同改变，未隔离因果。"}


def errors_check(root, jobs):
    # 先根据各箱边界与有效时长选取支持，不依赖原表给出的 common 字段。
    reps = ("whole","position","dips")
    scales = (60,900)
    bins = defaultdict(dict)
    for r in rows(root, "nlr/bins"):
        if float(r["origin_s"]) != 0:
            continue
        run, rep = r["run_id"], r["representation"]
        bs, t = int(r["scale_s"]), int(r["bin_start_s"])
        require(run in jobs and rep in reps and bs in scales and t >= 0 and t % bs == 0, "箱键错误")
        records = bins[run, rep, bs]
        require(t not in records, "箱重复")
        duration = float(r["valid_s"])
        end = min(t + bs, float(jobs[run]["span_s"]))
        near(end, r["bin_end_s"], "箱界")
        good = end >= t + bs - 1e-8 and duration >= .95 * bs - 1e-7
        require(good == (r["kept"]=="True"), "整箱筛选不符")
        measured = float(r["actual_kWh"] or 0) * 3_600_000
        modelled = float(r["reconstructed_kWh"] or 0) * 3_600_000
        if duration > 0:
            near(measured / duration, r["actual_W"], "实测箱均功率")
            near(modelled / duration, r["reconstructed_W"], "重构箱均功率")
        records[t] = (duration, measured, modelled, good, r["common"]=="True")
    eligible = lambda r: float(r["origin_s"]) == 0 and r["rule_id"] == "matched"
    summaries = unique(filter(eligible, rows(root,"nlr/simplification")),
                       lambda r:(r["run_id"], r["representation"], int(r["scale_s"])))
    reports = unique(filter(eligible, rows(root,"nlr/compression")),
                     lambda r:(r["representation"], int(r["scale_s"])))
    require(len(summaries)==len(jobs)*6 and len(reports)==6, "汇总支持不完整")
    result = defaultdict(list)
    count = Counter()
    single = 0
    for run, job in jobs.items():
        expected = {}
        for rep in reps:
            minute, quarter = (bins[run,rep,bs] for bs in scales)
            keep = {60:set(), 900:set()}
            for start, row in quarter.items():
                chunk = range(start, start+900, 60)
                if row[3] and all(minute[t][3] for t in chunk):
                    for j in range(3):
                        near(math.fsum(minute[t][j] for t in chunk),row[j],"15 个分钟箱与 900 秒箱",1e-5)
                    keep[60].update(chunk)
                    keep[900].add(start)
            require(keep[900], "无共同 900 秒支持")
            for bs, data in ((60, minute), (900,quarter)):
                key = run,rep,bs
                require(len(data)==math.ceil(float(job["span_s"])/bs), "缺箱")
                require(keep[bs]=={t for t, x in data.items() if x[4]}, "同支持筛选不符")
                near(math.fsum(x[0] for x in data.values()),job["valid_s"],"全窗时间")
                for j in (1,2):
                    near(math.fsum(x[j] for x in data.values())/3_600_000,job["node_kWh"],"全窗能量守恒",1e-8)
                observed = {t:data[t][:2] for t in keep[bs]}
                require(expected.setdefault(bs,observed)==observed, "表示间实测支持变化")
                vals = [data[t] for t in sorted(keep[bs])]
                sec = math.fsum(x[0] for x in vals)
                error = math.fsum(abs(x[2]-x[1]) for x in vals)
                worst = max(abs(x[2]-x[1])/x[0] for x in vals)
                mae = error / sec
                summary = summaries[key]
                require(len(vals) == int(summary["bins_kept"]), "保留箱数不符")
                near(sec,summary["valid_s"],"作业有效秒")
                near(mae,summary["weighted_mae_W"],"逐作业 MAE")
                near(worst,summary["max_abs_error_W"],"逐作业最大误差")
                near(error/3_600_000,summary["sum_abs_error_kWh"],"绝对电量差")
                result[rep,bs].append((mae,sec,worst))
                if rep == "whole":
                    count[bs] += len(vals)
                    single += int(bs==900 and len(vals)==1)
    require((count[60], count[900], single)==(5010,334,3), "共同支持有变")
    output = {}
    for (rep, bs), vals in result.items():
        errors, seconds, worst = zip(*vals)
        stats = {"job_median_MAE_W":statistics.median(errors),"job_mean_MAE_W":statistics.mean(errors),
                 "seconds_MAE_W":math.fsum(e*s for e,s in zip(errors,seconds))/math.fsum(seconds),
                 "worst_W":max(worst)}
        reference = reports[rep,bs]
        for k, v in stats.items():
            near(v, reference[k], k)
        require(int(reference["jobs"])==len(jobs) and int(reference["bins"])==count[bs], "统计分母有变")
        output.setdefault(str(bs),{})[rep] = stats
    return {"jobs":len(jobs),"matched_bins_60s":count[60],"matched_bins_900s":count[900],
            "single_900s_jobs":single,"estimates_W":output,
            "scope":"以共同观测起点分箱，逐作业按有效秒加权。均值、位置和深谷来自事后资料。单箱作业不能据此判断稳定性。"}


def check(root):
    root = Path(root)
    jobs = unique((x for x in rows(root,"nlr/jobs") if x["window_kind"]=="full"),lambda x:x["run_id"])
    return {"status":"PASS", "LoRA":power_check(root,jobs), "matched":errors_check(root,jobs),
            "boundary":"公开汇总表交叉核算，未重新读取原始遥测。仅限 GPU，不能代表整机、设施或事前预测误差。"}


if __name__ == "__main__":
    print(json.dumps(check(Path(__file__).resolve().parent), ensure_ascii=False, indent=2, allow_nan=False))
