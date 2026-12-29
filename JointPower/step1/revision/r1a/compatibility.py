"""R1a. Pure air cooling compatibility for the original one-day demonstration."""
import json


def _check(site, case, pool, key, method):
    locus = f"site={site['site']} case={case['case_id']} {pool}={key} cooling={method!r}"
    if site["thermal_template"] != "DX_DAY_V1" or site["thermal_mode"] != "A":
        raise ValueError(locus + "，此适配器仅支持 DX_DAY_V1 风冷正常模式 A")
    if method == "air":
        warning = ""
    elif (method == "unspecified" and site["site"] == "planning_site" and site["formal"] is False
          and site["evidence"] == "synthetic_scenario" and site["source_series"] == "day"
          and site["start"] == "2026-01-01T00:00:00+08:00"):
        warning = "ASSUMED_AIR_DEMO_ONLY"
    else:
        raise ValueError(locus + "，与单区风冷冲突或没有兼容性依据")
    return dict(case_id=case["case_id"], site=site["site"], resource=pool, key=key,
                cooling=method, model="DX_DAY_V1", warning=warning, verified=False)


def inference(data, case, site):
    layout = json.loads((data/"layout.json").read_bytes())
    return [_check(site, case, "inference_group", g["id"], g.get("cooling")) for g in layout["groups"]]


def training(request, case, site):
    # Keep the immutable Training Step7 request schema intact.
    # Per-host declarations belong to the station layer.
    hosts = request["inventory"]
    declarations = site.get("training_cooling", {})
    if "cooling" in request:
        raise ValueError(f"site={site['site']} training_group={hosts} cooling={request['cooling']!r} "
                         "训练冷却方式须逐机声明在 site.training_cooling，不能传入 Step7")
    if not isinstance(declarations, dict) or not set(declarations).issubset(hosts):
        raise ValueError(f"site={site['site']} training_cooling 引用了库存外主机或未逐机指定")
    return [_check(site, case, "training_host", h, declarations.get(h, "unspecified")) for h in hosts]


def preflight(data, cases, site):
    rows = []
    for case in cases:
        if int(case["infer_hosts"]):
            rows.extend(inference(data, case, site))
        if int(case["train_hosts"]):
            request = json.loads((data/case["train_json"]).read_bytes())
            rows.extend(training(request, case, site))
    return rows
