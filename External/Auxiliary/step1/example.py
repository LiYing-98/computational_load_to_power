"""Explicit synthetic inputs only. No site default or upstream dependency."""
import json
import auxiliary


def example():
    windows = [dict(start="2026-01-01T00:00:00+08:00", duration_s=900),
               dict(start="2026-01-01T00:15:00+08:00", duration_s=300)]
    cases = [
        ("fixed", {"fixed_kW": 4.9}, "T01", "人工给值，直接采用"),
        ("area", {"area_m2": 2000, "q_W_m2": 2.45}, "T01", "显式选择的验算情景"),
        ("zero", {"fixed_kW": 0, "area_m2": 2000, "q_W_m2": 2.45}, "T01", "确认零优先"),
        ("unknown", {"area_m2": 2000}, "T01", "待补实测均值或适用系数"),
    ]
    results = {}
    for label, args, evidence, use in cases:
        result = auxiliary.series(windows, **args)
        # Only this five-field projection is valid for a downstream PSD call.
        projection = [dict(start=w["start"], duration_s=w["duration_s"],
                           it_kW=950, cooling_kW=98, other_aux_kW=w["other_aux_kW"])
                      for w in result["rows"]]
        results[label] = dict(scope="同一假设投运区，正常市电，仅接口演示", usage=use,
                              evidence_id=evidence, source="任务书第四节及人工输入",
                              units="kW, m², W/m², s, kWh", parameters=args,
                              point=auxiliary.point(**args), series=result, psd_rows=projection)
    return results


if __name__ == "__main__":
    print(json.dumps(example(), ensure_ascii=False, indent=2, allow_nan=False))
