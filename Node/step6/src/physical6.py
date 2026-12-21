"""Read-only lineage and physical eligibility. Explanatory inputs never supply planning W."""
from collections import Counter, defaultdict
from math import isclose
from base6 import ROOT, rows, doc, digest, js, source, save, write, yes


def verify(condition, key):
    if not condition:
        raise ValueError(f"物理证据与冻结口径不一致 {key}")


def index(data, key):
    d = {r[key]: r for r in data}
    verify(len(d) == len(data) and "" not in d, key)
    return d


def joined(data):
    return " / ".join(dict.fromkeys(str(x) for x in data if x != ""))


class Audit:
    def __init__(self):
        self.inputs, self.bounds, self.facts = [], {}, []

    def get(self, path, key, use, reader=rows):
        p = ROOT / path
        self.inputs.append(source(p, key, use, False))
        return reader(p)

    def boundary(self, bid, family, path, key, host, inventory, state, active, window,
                 meter, mapping, additivity, permitted, gap, **detail):
        verify(bid not in self.bounds and gap and permitted, bid)
        self.bounds[bid] = dict(boundary_id=bid, source_family=family, local_table=path,
            record_key=key, host_id=host, hardware_capacity=inventory, state=state,
            participating=active, window_clock=window, meter_scope=meter,
            mapping_evidence=mapping, additive_rule=additivity, evidence_use=permitted,
            transfer_gap=gap, formal_node=False, **detail)

    def fact(self, bid, path, key, metric, value, unit, nature, rule, limitation):
        verify(bid in self.bounds and limitation, bid)
        self.facts.append(dict(anchor_id=f"{bid}::{metric}", boundary_id=bid,
            local_table=path, record_key=key, metric=metric, value=value, unit=unit,
            evidence_kind=nature, derivation=rule, restriction=limitation, formal_node=False))


def gpu(a):
    e = "step8_exp_1/"
    frozen = a.get("step8_exp_1_2/00_protocol/frozen_sources.json", "path+sha256", "回溯扩展冻结父表", js)
    for k, r in frozen.items():
        p = ROOT / r["path"]
        verify(p.stat().st_size == r["bytes"] and a.get(r["path"], k, "冻结父文件身份", digest) == r["sha256"], k)
    p = e+"02_task_A_coverage/saturation_point_membership.csv"
    pts = index(a.get(p, "paper_row_id", "回查稳定点、需求时钟与近峰证据"), "paper_row_id")
    g = e+"01_data/scan_group_manifest.csv"
    groups = index(a.get(g, "scan_group_id", "部署、扫描条件及可比限制"), "scan_group_id")
    curves = index(a.get(frozen["references"]["path"], "ref_paper_row_id", "核配置锚点而非最大值"), "ref_paper_row_id")
    cls = index(a.get(e+"02_task_A_coverage/scan_group_classification.csv", "scan_group_id", "近峰平台或峰后多点下降"), "scan_group_id")
    verify(pts.keys() == curves.keys() and groups.keys() == cls.keys(), p)
    verify(len(groups) == 72 and len(pts) == 565, p)
    for i, r in pts.items():
        s = groups[r["scan_group_id"]]
        verify(all(r[k]==s[k] for k in ("gpu_model","model_id","task","num_gpus","split","weight_precision",
                "tensor_parallel","data_parallel","expert_parallel","seed")), i)
        verify(curves[i]["scan_group_id"]==r["scan_group_id"] and curves[i]["C_ref"]==r["C"], i)
        verify(isclose(float(r["Q"]),float(r["output_throughput_tokens_per_sec"])/float(r["avg_output_len"]),rel_tol=1e-12), i)
    for k, r in groups.items():
        point = [v for v in pts.values() if v["scan_group_id"]==k]
        verify(len(point)==int(r["stable_rows"]), k)
        cfg = "{model_id} {task} {weight_precision} TP{tensor_parallel} DP{data_parallel} EP{expert_parallel}".format(**r)
        a.boundary("G."+k, "ML.ENERGY V3", g, k, "", r["gpu_model"]+" 可见 ×"+r["num_gpus"],
            "S2 充分供应，扫描并发上限",cfg,
            "请求进度定稳态起止。GPU 能量/窗长，Q 为稳态输出 token/s 除全程平均输出长度",
            "Zeus 可见组总 W。Prometheus 约 1 s 的批量填充率只辅助筛选",
            r["comparison_quality"]+" | "+r["runtime_engine_flags"],
            "组总量只用一次。未证实装全卡时，须补同窗未参与卡",
            "同组历史 X。事前可迁移定义、特征与受支持的条件计算",
            "无实装卡号、电源路、同机身份和全封装证据。实际到达率迁移未验证",
            deployment_policy="C="+r["stable_C"]+"，重复轮次="+r["repeat_values"], windows=len(point))
    ng = sum(yes(r["strong"]) for r in cls.values())
    np = sum(yes(r["direct_evidence"]) for r in pts.values())
    eq = e+"05_transfer_validation/equivalence_evidence.csv"
    screen = a.get(eq,"run_key_low+run_key_high","既有近似负荷配对两端资格")
    verify((ng,np,len(screen))==(32,158,113) and not any(yes(r["both_stable"]) for r in screen), eq)
    for i in ("P0010","P0014","P0123","P0130"):
        r = pts[i]
        for col, unit in (("Q","估计请求/s"),("P","W/可见组"),("C","序列"),("num_request_repeats","轮")):
            a.fact("G."+r["scan_group_id"],p,i,i+"_"+col,r[col],unit,"历史 X",
                   "冻结 "+col+"。"+r["primary_class"],"扫描点，不能填作新项目参考容量或实测锚点")
    return ng, np


def cpu(a):
    c1, c2, c3 = "CPU/step1/01_data/", "CPU/step2/01_data/", "CPU/step3/02_data_audit/"
    m = a.get(c1+"measurement_gate.json", "proxy_status", "ML 顶层 0+2 域", js)
    verify(m["n_verified"]==0 and m["proxy_status"]=="proxy_only", c1)
    p = c1+"coverage_summary.csv"
    for r in a.get(p, "cohort+dimension+category", "分硬件区分缺测和代理"):
        if r["cohort"]!="all" or r["dimension"]!="gpu_model": continue
        bid = "C1."+r["category"]
        a.boundary(bid, "ML.ENERGY V3", p, "all/gpu_model/"+r["category"], "",r["category"],"文本推理",
            "每次运行按可见卡", "官方稳态能量与秒，非连续 CPU 轨迹", "RAPL 0+2 顶层代理，1 排除，DRAM 子域另列",
            "仅 H100 侧有记录，无主机级拓扑，日期和硬件混杂", "不可将 0+1+2 或子域并入 C",
            "核代理可见性","无 N、域映射和插槽，缺测不插补",windows=r["n_runs"])
        a.fact(bid,p,r["category"],"CPU_proxy_stable",r["n_main_proxy"],"运行","代理覆盖",
               f"原有 {r['n_cpu']}/{r['n_runs']} 次有字段，稳定代理计数","无已核全封装")
    gate = a.get(c2+"measurement_gate.json","session_id","主机与代理资格",js)
    hw = index(a.get(c2+"hardware_inventory.csv","session_id","NLR 区分平台、实机",),"session_id")
    p = c2+"window_quality.csv"
    w = [r for r in a.get(p,"window_id","按主窗检查 CPU、GPU 共同有效秒") if yes(r["is_primary"])]
    q = a.get(c2+"channel_quality.csv","session_id+channel_id","顶层负差分与时标")
    verify(len(w)==len(index(w,"run_id"))==2424 and not gate["verified_full_cpu"], p)
    for s in gate["sessions"]:
        key = s["session_id"]
        h = hw[key]
        ww = [r for r in w if r["session_id"]==key]
        verify(len(ww)==s["eligible"] and all(r["host_id"]==h["host_id"]==s["host_id"] and
            r["job_id"]==h["job_id"] and float(r["valid_s"])>=.95*float(r["duration_s"]) and
            isclose(float(r["valid_s"])/float(r["duration_s"]),float(r["coverage"])) for r in ww), key)
        cpuq=[r for r in q if r["session_id"]==key and r["channel_id"] in ("cpu0","cpu1")]
        verify(len(cpuq)==2 and all(int(r["reverse"])==int(r["dt_duplicates"])==0 for r in cpuq),key)
        nneg=sum(int(r["negative_or_wrap"]) for r in cpuq)
        bid = "C2."+key
        a.boundary(bid,"NLR Kestrel",p,key+" is_primary",h["host_id"],
            h["cpu"]+" 双路仅平台参考，"+h["gpu"]+" ×"+h["num_gpus"],s["family"],h["model"]+"，可见 "+h["visible_gpu_indices"],
            {"rate":"调用后 60–240 s 候选段","finite":"整秒完成戳回推，写入滞后未知","offline":"离线执行起止，无在线待机"}[s["family"]]+"，同作业本地钟约 100 ms",
            "RAPL 顶层 0+1 能量差，四 NVML 同时有效，前向保持","作业 "+h["job_id"]+"，共同时长加权，缺口断开",
            "去除嵌套 core 与负差分，不推断回绕。无 N 不可相减","仅同会话代理",
            "不同模式各一台，主机、会话及任务混杂。无逐机插槽映射",windows=len(ww),
            deployment_policy="vLLM "+h["vllm_version"]+" TP "+h["tp"]+" "+h["precision"])
        a.fact(bid,p,key,"min_CG_coverage",min(float(r["coverage"]) for r in ww),"比例","代理窗",
               "主窗交集有效秒/窗长取最小值","不具备整机通道")
        a.fact(bid,c2+"channel_quality.csv",key,"negative_counter",nneg,"通道区间","累计能量异常",
               "cpu0 与 cpu1 的负差分个数之和","非时长，不据计数臆测丢失能量")
    p = c3+"source_audit_summary.csv"
    domains = a.get(c3+"measurement_domains.csv","measurement_domain_id","区分封装、进程、估算与平台")
    hosts = a.get(c3+"hardware_inventory.csv","hardware_config_id","可回连硬件与候选配置")
    sources = a.get(p,"source_id","逐源核跨硬件支持")
    verdict = a.get("CPU/step3/04_model_evaluation/scientific_verdict.json","evidence_level","跨机支持门",js)
    verify(len(sources)==10 and verdict["evidence_level"]=="D0" and not verdict["primary_label_count"],p)
    for r in sources:
        k = r["source_id"]
        verify(int(r["n_VR"])==0,k)
        dd = [x for x in domains if x["source_id"]==k]
        hh = [x for x in hosts if x["source_id"]==k]
        a.boundary("C3."+k,"CPU3/"+k,p,k,"",joined(x["hardware_config_id"]+" "+(x["cpu_sku"] or x["candidate_sku"])+" "+x["gpu"]+" "+x["hardware_grade"] for x in hh),
            r["branch"],joined(x["gpu_platform_reference"] for x in hh),joined(x["clock"]for x in dd),
            joined(x["backend"]+" "+x["native_domain"]for x in dd),r["record_meaning"],
            joined(x["excluded_or_overlap"] for x in dd) or "无独立可加量",
            "来源审查。S02 只承接 v2，旧版不累加" if k=="S02" else "来源审查，禁止跨数据集借瓦数","无已核逐运行全封装，仍缺 "+r["action"])

def prior_nodes(a):
    n1,n2,n3,n4 = ("Node/step"+str(i)+"/" for i in range(1,5))
    p = n1+"02_measurement/source_counts.csv"
    ch = a.get(n1+"02_measurement/channel_map.csv","channel_id","整机与分项的时标、域及重复")
    for r in a.get(p,"source_id","先前七类来源分母与结构"):
        s = r["source_id"]
        d = [x for x in ch if x["source_id"]==s]
        a.boundary("N1."+s,"Node1/"+s,p,s,"",r["unit"],r["level"],joined(x["device_set"] for x in d),
            joined(x["clock"] for x in d),joined(x["channel_id"]+" "+x["raw_unit"] for x in d),
            r["raw"],joined(x["limitation"] for x in d),"分项结构和同源去重",r["reason"])
    p = n1+"analysis_windows.csv"
    ac = [r for r in a.get(p,"source_id+run_id","MLPerf 三路交流独立整机锚点") if r["source_id"]=="N02"]
    fields=set('run_id N_W trace_sha256 host_id platform cpu_sku state model clock duration_s port source_locator alignment_method'.split())
    missing=fields-set.intersection(*(set(r) for r in ac)) if ac else fields
    if missing:
        raise ValueError('N02 缺少完整重建列 '+', '.join(sorted(missing))+'。仅核对公开 N_W 请运行 revision_6_1/n02.py')
    verify(len(ac)==len(index(ac,"trace_sha256"))==7, p)
    for r in ac:
        bid = "N1."+r["run_id"]
        a.boundary(bid,"MLPerf Lenovo",p,r["run_id"],r["host_id"],r["platform"]+" "+r["cpu_sku"],
            r["state"],r["model"]+"，实装八卡，参与卡号未证",r["clock"]+"，"+r["duration_s"]+" s",
            r["port"],r["source_locator"],"WT500 三路合计，只算一次","整机交流输入量级",
            "无同步全卡与 CPU，不可借 ML.ENERGY 同卡型数据补减。跨段主机身份未证",windows=1)
        a.fact(bid,p,r["run_id"],"AC_mean",r["N_W"],"W/台","历史实测积分",r["alignment_method"],"非新项目运行值")
    p=n2+"planning_values.csv"
    cards=index(a.get(p,"target_id","区分 S0、S1 与持模、离线静置"),"target_id")
    verify(Counter(r["grade"] for r in cards.values())==dict(A=15,B=22,C=10,D=125),p)
    for k,r in cards.items():
        if r["device_id"] not in ("P01","P06"):continue
        bid="N2."+k
        gap=r["gap_reason"] or r["applicability"] or r["eligibility_note"]
        a.boundary(bid,r["source_id"],p,k,"",r["normalized"],r["state"]+" "+r["requirement"],
            joined((r["deployment"],r["software"],r["model"])),r["locator"],r["measurement"],
            r["parameter_id"],"每卡值和组总值二选一","相同硬件、服务与策略确认后作来源内参考",
            gap+" 未证明 S2 未参与卡同态",deployment_policy=r["policy"])
        a.fact(bid,p,k,"board_mean",r["mid_W"],r["unit"],"Node2/"+r["grade"],
               "mid_W，缺值保留空白","不跨状态，不移植到运行中的 S2 闲卡")
    p=n2+"analysis_pairs.csv"
    pair=index(a.get(p,"pair_id","同四卡裸空闲至清醒待机对照"),"pair_id")["A1_multi_gpu_tp4_baseline"]
    for state in ("S0","S1"):
        v=cards["P01_"+state]
        verify(v["group_W"]==pair[state+"_W"] and v["parameter_id"]==pair[state.lower()+"_id"],state)
    delta=(float(pair["S1_W"])-float(pair["S0_W"]))/int(pair["cards"])
    verify(isclose(delta,float(pair["delta_per_card_W"])),p)
    a.fact("N2.P01_S1",p,pair["pair_id"],"S1_minus_S0",delta,"W/卡","同卡差",
        pair["devices"]+" 四卡两态组总之差除以 4","默认策略，非运行调档或保证削减")
    p=n3+"parameters/whole.csv"
    cache=index(a.get(n3+"results/step4_interface.csv","reference_id","修订后基准、差额与连接资格"),"reference_id")
    raw=index(a.get(p,"reference_id","配置、厂商估算和单边约束"),"reference_id")
    verify(len(raw)==67 and raw.keys()==cache.keys(),p)
    for i,r in raw.items():
        d=cache[i]
        verify(all(d[k]==r[k] for k in ("state","N_port","family","cards","unit")),i)
        verify(not d["B_b_W"] and all(d[k]=="False" for k in ("can_use_N0","can_derive_B","can_connect_gpu")),i)
        verify(r["N_b_W"]==d["model_only_N_W" if i=="F10" else "N_b_W"], i)
        bid="N3."+i
        a.boundary(bid,r["family"],p,i,"",joined([r["model"],r["accelerator"]+" ×"+r["cards"] if r["cards"] else r["accelerator"],
            r["cpu"],r["node_count"]+" 台/柜，各 "+r["npu_per_node"]+" 卡" if r["unit"]=="rack" else ""]),
            r["state"],r["source_state"],r["statistic"]+"，窗口已知="+r["window_known"],
            joined((r["N_port"],d["G_port"],d["CPU_port"],d["DRAM_scope"])),r["locator"],
            "基准已含原状态各项，不接运行绝对 G。"+d["B_method"],r["evidence_type"]+"，限原配置",
            joined((r["limitations"],d["interface_gap"])) or "全路与逐卡同步缺证",deployment_policy=r["policy"],
            feed_evidence=r["complete_feeds"])
        if i in ("N05","N06","N09","F01","F02","F11","HW15","HW16","F10"):
            metric="strict_lower" if i=="N06" else "whole_reference"
            v=r["lower_exclusive_W"] if i=="N06" else r["N_b_W"]
            verify(v, i)
            a.fact(bid,p,i,metric,v,"W/柜" if r["unit"]=="rack" else "W/台",r["evidence_type"],r["raw_observation"],r["limitations"])
            if i=="F10":
                verify(float(d["model_only_N_W"])-float(d["model_only_G_W"])==float(d["model_only_B_W"]),i)
                a.fact(bid,n3+"results/step4_interface.csv",i,"B_model_only",d["model_only_B_W"],"W/台",
                    "模型拼和","model_only_N_W−model_only_G_W","非实测，不能作为 B 标签")
    d=a.get(n3+"parameters/coverage.csv","target_id","核方向分母与条件值")
    verify(len(index(d,"target_id"))==184 and not any(yes(r["reliable_B"]) for r in d),n3)
    verify(Counter((r["target"],r["value_kind"])for r in d)==
         {("N0","missing"):52,("S1","missing"):20,("B_b","point"):1,("B_b","bound"):3,("B_b","missing"):48,
          ("N_b","point"):10,("N_b","bound"):4,("N_b","missing"):46},n3)
    p=n4+"results/step5_interface.csv"
    x=index(a.get(p,"row_id","逐键核 J4、单颗与整机单位和准入"),"row_id")
    refs=index(a.get(n4+"evidence/sources.csv","source_id","Kestrel 原报及原机参考定位"),"source_id")
    verify(len(x)==8197 and [k for k,r in x.items() if yes(r["eligible_cpu"])]==["W_IJAVA_0"] and
           not any(yes(r["eligible_node"]) or yes(r["eligible_residual"]) for r in x.values()),p)
    j4=[r for r in x.values() if r["source_id"]=="J4"]
    verify(len(j4)==15 and all(r["unit"]=="W/通道" for r in j4),p)
    for r in [x["W_IJAVA_0"],x["W_Kpaper_idle"],x["W_Kpaper_stress"]]+[r for r in j4 if r["pair_id"]]:
        k=r["row_id"]
        ref=refs[r["source_id"]]
        bid="N4."+k
        a.boundary(bid,ref["family_id"],p,k,r["host_id"],joined((r["platform"],r["cpu_model"],r["sockets"]+" 路" if r["sockets"] else "")),
            joined((r["from_state"],r["to_state"])),r["gpu_model"],r["statistic"],r["CPU_port"]+" "+r["CPU_scope"],
            ref["locator"],r["DRAM_scope"],r["host_scope"],r["reason"]+"，不可作为未知服务器 C")
        if r["pair_id"]:
            verify(isclose(float(r["proxy_after_W"])-float(r["proxy_before_W"]),float(r["proxy_delta_W"]),abs_tol=1e-7),k)
        a.fact(bid,p,k,"CPU_delta_proxy" if r["pair_id"] else "CPU_reported",
            r["proxy_delta_W"] if r["pair_id"] else r["reported_W"],r["unit"],r["value_type"],
            r["statistic"],r["reason"])
    targets=a.get(n4+"parameters/coverage_counts.csv","target","未知服务器 CPU 直接准入")
    verify(sum(int(r["applicable"]) for r in targets)==659 and all(r["admitted"]=="0" for r in targets),n4)
    p=n4+"revision/c2_summary.csv"
    for r in a.get(p,"mode+method","同主机与跨主机 CPU 代理借值差异"):
        if r["mode"]=="pooled":continue
        bid="C2.S_"+r["mode"]
        verify(r["host_id"]==a.bounds[bid]["host_id"],bid)
        a.fact(bid,p,r["mode"]+"/"+r["method"],"proxy_MAE_"+r["method"],r["MAE_W"],"W/双顶层代理",
            "同一批留出代理窗","全部 "+r["n"]+" 窗，"+r["method"],"主机、会话和任务模式共同变化，不推广到未知机器")

def stage5(a):
    n="Node/step5/"
    def get(name,key,use):
        return index(a.get(n+"evidence/"+name+".csv",key,use),key)
    hosts=get("hosts","host_id","实装容量、主机身份及插槽")
    dep=get("deployments","deployment_id","模型、服务、并行、策略与参与卡证据")
    channels=get("channels","channel_id","逐表时钟和电源边界")
    sources=get("sources","source_id","区分原表、近似和实验族")
    p=n+"evidence/windows.csv"
    groups=defaultdict(list)
    for r in get("windows","window_id","仅核窗口元数据映射，不在此重复插值或重计授权").values():
        s,h,k=r["source_id"],r["host_id"],r["deployment_id"]
        verify(h in hosts and dep[k]["host_id"]==h and s in sources, r["window_id"])
        ids=r["channel_ids"].replace("|"," ").split()
        verify(ids and len(ids)==len(set(ids)) and all(channels[x]["host_id"]==h for x in ids),r["window_id"])
        groups[s,h,k].append(r)
    for (s,h,k),ww in sorted(groups.items()):
        b="N5."+s+"."+h+"."+k
        host,d=hosts[h],dep[k]
        ids=sorted({x for r in ww for x in r["channel_ids"].replace("|"," ").split()})
        cc=[channels[i] for i in ids]
        app=joined(d[f] for f in ("model","engine_version","precision","service_mode","placement","background"))
        cfg=joined(lbl+"="+d[f] for f,lbl in (("TP","TP"),("instances","实例"),("power_cap_W","上限 W"),("power_cap_scope","范围"),("power_cap_policy","策略")) if d[f])
        active=joined(r["active_gpus"] for r in ww) or d["active_gpus"]
        card=joined((app, "参与数 "+active if active else "",d["active_gpu_ids"],d["inactive_gpu_states"]))
        clocks=joined((joined(r["statistic"] for r in ww),joined(x["clock_source"] for x in cc),
                       joined(x["channel_id"]+" "+x["sample_ms"]+" ms" for x in cc if x["sample_ms"])))
        mapping=joined((host["host_proof"],host["physical_gpu_ids"],host["physical_socket_ids"],d["evidence"],sources[s]["locator"]))
        if s=="O5P":
            # The shared host catalogue also lists sensor indices from O5N. A paper row
            # has no aligned telemetry or verified physical IDs.
            mapping=joined((d["evidence"],sources[s]["locator"],"仅论文八卡平台，未取得逐卡与插槽映射"))
            clocks=joined((clocks,"900 s 运行，无逐通道时间戳"))
            host=dict(host,cpu_sku="",installed_sockets="",cpu_policy="",active_feeds="")
        use={"S02":"原报整数均值及同部署端点 X","O5P":"仅表 VI 同分母折算及部署对照 X",
             "O5N":"仅同日 UTC 交集诊断 X，禁止与 O5P 配窗"}.get(s,"仅按来源内诊断或说明计量缺口")
        rule={"S02":"原报 G 含双卡，B 含 C，R 含独立 DRAM，Other 为倒差",
              "O5P":"G 活跃和闲卡两项互斥。强度转 W 一次，剔除 PUE",
              "O5N":"按 NG、NGC 各自交集。C0+C1，Sum 仅闭合，转速不换 W",
              "T5KIM":"双逻辑卡求和，DRAM 不再加",
              "T5UTIL":"三路 PDU 可汇总，缺归属不拆成单机"}.get(s,"无可迁移独立分量，禁止跨表相减")
        a.boundary(b,ww[0]["family_id"],p,joined((s,h,k)),h,
            joined((host["gpu_sku"],"实装申报 "+host["installed_gpus"] if host["installed_gpus"] else "",
                    host["cpu_sku"],host["installed_sockets"]+" 路 CPU" if host["installed_sockets"] else "")),
            joined(r["state"] for r in ww),card,clocks,
            joined(joined((x["meter_kind"],x["meter_boundary"])) for x in cc),mapping,rule,use,
            joined([*(r["exclusion"] for r in ww),*(x["gap"] for x in cc)]),
            deployment_policy=joined((cfg,host["cpu_policy"])),feed_evidence=host["active_feeds"],
            channel_keys="|".join(ids), windows=len(ww))
        if s in ("S02","O5P"):
            for r in ww:
                verify(not any(r[q] for q in ("mask_NG","mask_NGC","valid_NG_s","valid_NGC_s")),r["window_id"])
                for col in ("N_W","G_W","B_W","C_W","R_W"):
                    a.fact(b,p,r["window_id"],r["window_id"]+"_"+col,r[col],"W/台",r["evidence_grade"],
                           r["statistic"]+"。"+col+" 按原表，B=N−G，R=B−C",r["exclusion"])
    verify(len(groups)==222,p)
    return len(groups)


def build(out):
    a=Audit()
    reports={
        "step8/09_final_evaluation/final_research_report.md":"P_total",
        "step8_exp_1/reports/data_and_comparability.md":"Q_tok",
        "step8_exp_1/reports/production_transfer_validation.md":"not_yet_validated",
        "step8_exp_1_2/reports/prediction_api.md":"B3_extra_trees",
        "CPU/step1/reports/measurement_audit.md":"proxy_only",
        "CPU/step2/reports/timebase_audit.md":"reading-time",
        "CPU/step3/reports/executive_summary.md":"D0",
        "Node/step1/reports/final_research_report.md":"WT500",
        "Node/step2/reports/final_research_report.md":"H100",
        "Node/step3/reports/revision.md":"T3",
        "Node/step4/revision/report.md":"W/通道",
        "Node/step4/revision/supplement.md":"NLR",
        "Node/step5/revision/report.md":"5.1"
    }
    for p,term in reports.items():
        verify(term in a.get(p,term,"来源解释及历史限制",doc), p)
    ng,np=gpu(a)
    cpu(a)
    prior_nodes(a)
    n=stage5(a)
    verify(len(index(a.facts,"anchor_id"))==len(a.facts),"anchors")
    detail={
        "anchor_id":"表内唯一的证据键","boundary_id":"物理口径键，回连 audit/boundaries.csv",
        "local_table":"研究仓库相对路径","record_key":"原始键或筛选组合，口径表内为来源、主机、部署等",
        "metric":"被引量，strict_lower 为严格大于，缺失不插补","value":"按本行 unit 保留原值或经核对的计算值",
        "unit":"按原分母和边界给定单位","evidence_kind":"实测、论文报告、估算、代理或支持统计",
        "derivation":"原列、公式或筛选依据","restriction":"禁止迁移或相加的原因",
        "formal_node":"本表不授予正式整机资格","source_family":"原来源族或阶段限定来源键，不能据此计算独立台数",
        "host_id":"历史主机键，仅限来源内解释，可能为平台占位","hardware_capacity":"设备构成、数量或参考配置",
        "state":"来源内状态或分支","participating":"参与范围或部署描述，非 UUID 证明",
        "window_clock":"窗口口径、名义采样或校时限制","meter_scope":"计量端口及域",
        "mapping_evidence":"身份依据、定位或边界说明","additive_rule":"加减与去重限制",
        "evidence_use":"可用范围","transfer_gap":"约束或仍需核验内容",
        "deployment_policy":"已披露并行与策略","windows":"本行原始记录数，可能含重叠或多尺度窗",
        "feed_evidence":"全路证据或未知","channel_keys":"Step5 关联表计通道，竖线分隔"
    }
    check={k for r in [*a.facts,*a.bounds.values()] for k in r}
    verify(check==detail.keys(),check^detail.keys())
    write(out/"audit/physical_sources.csv",a.inputs)
    write(out/"audit/boundaries.csv",a.bounds.values())
    write(out/"results/upstream_evidence.csv",a.facts)
    write(out/"audit/physical_dictionary.csv",[dict(field=k,unit={"value":"见 unit","windows":"条","formal_node":"布尔"}.get(k,"文本"),
            calculation=v,missing="未披露、缺证或不适用，不作零",use="历史边界及来源追踪") for k,v in detail.items()])
    save(out/"audit/physical_findings.md",f"""# 从上游证据到规划输入

共 {len(a.bounds)} 条边界索引与 {len(a.facts)} 个核对项。见 [按键证据](../results/upstream_evidence.csv) 和 [物理口径](boundaries.csv)。键按阶段分开，例如 Node1 的 N02 是 Lenovo 交流运行窗，Node3 的 N02 是 Perlmutter 空闲节点。相同实验族会在不止一个阶段出现。表内数字不进入事前输入，来源行数不可加作独立硬件数。

## 需求与板卡

- 逐项核对扩展来源登记的 11 份父文件及其摘要。稳定 565 条中直接近峰或回落证据 {np} 条，72 组中 {ng} 组有近峰平台或多点峰后下降。仅在指定参考供给下取 k=1。Q 是稳态输出速率与全程平均输出长度之比。原 10% 内近似批量和 Q 的 113 对无一两端都稳定，固定部署外部到达率迁移仍未验证。
- 两个 B200 参考点 P0010、P0123 的历史 Q 约为 0.321 和 9.865 估计请求/s。前者四卡且仍在增长，后者单卡有峰后回落，原对照重复轮数 6 对 4。都不能定为新项目容量。缺独立容量时只给相对情景。
- Node2 的 172 项有 15 项 A、22 项 B、10 项 C，其余 125 项缺值。四卡 H100 SXM 的 g09–g12 在指定默认 vLLM TP4 下由 S0 到 S1 多 53.8784 W/卡。B200 裸空闲 P06_S0 为 184.868 W/卡，另一来源任务后持模 P06_M-post 为 245.746 W/卡，清醒待机 P06_S1 缺值。S2 中未参与卡需另取同机同态依据。不得用裸空闲、持模或离线引擎静置替代，也不能为已覆盖全卡的组再补闲卡。

## CPU 和整机

- ML.ENERGY 的 H100 侧 373 次中有 274 次稳定代理，B200 的 321 次无 CPU 记录。RAPL 索引不等同物理插槽。NLR 三台各一会话，定时、有限请求、离线分别 200、1024、1200 主窗，CG 交集均达 95%，缺 N。CPU3 跨机逐运行标签门为 D0。Kpaper 的 64.1、338.6 W 均按颗跨机统计，不能给这些会话配空闲或压力锚点。
- Node4 修订接口 8197 行中仅 IJAVA_0 的 20.85 W 为原机双封装裸空闲参考。J4 的 15 行均为 W/通道。659 项适用的未知服务器 CPU 问题无正式命中。跨机借值还混有会话与任务模式变化。
- Node1 已去重的 7 段 Lenovo 八卡 B200 三路 WT500 交流积分均值为 9009.94–10441.82 W/台，仅给特定整机负荷量级。缺同步 G，不能借同品牌卡组作差。Node3 的 60 个整机方向中 10 个条件点、4 个单侧界。52 个严格裸空闲、52 个可靠 B 和 20 个在线待机方向均无合格值。N05 的 1860 W 是 H100 节点 PDU/DCIM 中位数。F01、F02 分别为不同机型 IPMI 均值，不能并入同一区间。N06 八卡 B200 只知高于 2900 W。HW15、HW16 为互斥整柜厂商估算，不折算单台。N09 的 759.45 W 来自取整占比，禁止与 S02 表 III 拼作同步待机对。F10 的 700 W 只在模型列。
- 按 Step5 来源、主机、部署分 {n} 组核对窗口与计量映射。S02 有 BMC、双卡、双封装原报，BWG 第二张已在组内。O5P 依赖共用分母，不能与 O5N 的同名主机单日遥测对齐。IPMI、交流输入、直流或芯片域和机柜不可互换。单路未映射、无物理卡号、时钟未核或依赖倒推出的部件，不足以确定整机联合误差。

## 可直接沿用的规则

按同一物理机、部署、时间、测点和策略去重。直接 B 可只用 NG。比较 C+R 时在 NGC 交集上重算 B，C 仅计不重叠的全部封装，独立 DRAM 和边界内风扇、网络、存储、损耗等留在 R。B 已含 C 与 R。不同分母的均值或分位数不能直接作差。既有报告未公开掩码时保留缺项。缺合格的跨机 B 或独立 C、R 时保留参数，另给显式情景。整机预测精度尚未独立验证。
""")
