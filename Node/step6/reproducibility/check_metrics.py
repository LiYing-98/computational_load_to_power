"""Independent review from CSV only. No import of the combination pipeline or test answers.

check_upstream(out) adds a read-only, Parquet-to-delivery comparison when PyArrow
and the project inputs are available. No model files are deserialized.
"""
from pathlib import Path
from collections import Counter, defaultdict
from hashlib import sha256
from math import fsum, sqrt, isfinite, isclose, lcm
from itertools import product
from bisect import bisect_right
import json
import csv

LEVELS={"L0":(116,415,330),"L0A":(116,415,330),"L1":(116,415,330),
        "L2":(107,379,296),"L3":(107,379,296),"L4":(34,90,78)}
ROUTES=("A0","A1","A2","A3","A4","B1_ridge")
OK="observed_neighbourhood"
LABELS=("0–10%","10–25%","25–50%","50–75%","75–90%","90–100%")
SUPPORTS=(OK, "unobserved_reference_configuration","outside_observed_rho_range","sparse_rho_neighbourhood")


def need(x, msg):
    if not x:
        raise ValueError(f"Independent GPU audit: {msg}")


def num(v):
    x=float(v)
    need(isfinite(x),v)
    return x


def equal(row, detail, **kw):
    for k,x in kw.items():
        v=row[k]
        if x is None:
            ok=v==""
        elif type(x) in (int,float):
            ok=isclose(num(v),x,rel_tol=1e-10,abs_tol=1e-7 if k.endswith(("_W","_W2")) else 2e-10)
        else:
            ok=str(x)==str(v)
        need(ok,(detail,k,v,x))


def load(out,name,*keys):
    with (Path(out)/"results"/(name+".csv")).open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    index={tuple(a[k] for k in keys) if len(keys)>1 else a[keys[0]]:a for a in rows}
    need(len(index)==len(rows) and rows and all(all(y[k] for k in keys) for y in rows),name)
    return index


def check_upstream(out):
    """Read true confirmation records, verifying both identities before comparing numbers."""
    import pyarrow.parquet as pq
    repo=Path(__file__).resolve().parents[3]
    absolute=repo/"step8"
    hist=repo/"step8_exp_1_2"/"04_evaluation"
    receipt=json.loads((absolute/"08_confirmatory/predictions_frozen_receipt.json").read_bytes())
    lock=json.loads((hist/"evaluation_receipt.json").read_bytes())
    def parquet(base,rel,digest):
        f=(base/rel).resolve()
        need(f.is_relative_to(base.resolve()) and sha256(f.read_bytes()).hexdigest()==digest,rel)
        return pq.ParquetFile(f).read().to_pylist()
    parents=load(out,"gpu_parents","level","paper_row_id")
    runs=load(out,"gpu_runs","paper_row_id")
    levels=load(out,"gpu_levels","level")
    raw=load(out,"gpu_pairs","level","pair_id")
    abs_n=0
    for level,(n,_,_) in LEVELS.items():
        f,=[a for a in receipt["records"] if a["role"]=="Candidate_"+level]
        equal(levels[level],level,**{k:f[k] for k in ("algorithm","fit_id","level","target_strategy","prediction_sha256","n_rows","n_models")})
        actual=parquet(absolute,f["relative_path"],f["prediction_sha256"])
        need(len(actual)==n and {x["paper_row_id"] for x in actual}==
             {i for (j,i),y in parents.items() if j==level and y["eligible"]=="True"},level)
        for y in actual:
            i=y["paper_row_id"]
            for k in ("role","fit_id","level","algorithm","target_strategy"):
                need(y[k]==f[k],(k,i))
            need(y["model_id"]==y["diag_model_id"]==runs[i]["model_id"] and y["run_key"]==runs[i]["run_key"],i)
            equal(runs[i],i,num_gpus=y["num_gpus"])
            equal(parents[level,i],i,y_pred_total=y["y_pred_total"])
            factor=y["num_gpus"] if y["target_strategy"]=="G-perGPU" else 1
            need(isclose(y["y_pred_native_target"]*factor,y["y_pred_total"],abs_tol=1e-6,rel_tol=1e-9),i)
            abs_n+=1
    forecasts=parquet(hist,"predictions.parquet",lock["predictions_sha256"])
    ids={k for l,k in raw if l=="L1"}
    for method,value in (("B3_extra_trees","k_hat"),("B1_ridge","k_B1")):
        a=[r for r in forecasts if r["split"]=="confirmatory" and r["support"]=="full" and r["candidate_id"]==method]
        need({r["pair_id"] for r in a}==ids and len(a)==len(ids)==415,method)
        for r in a:
            i=r["pair_id"]
            for l in LEVELS:
                x=raw[l,i]
                terms={k:r[k] for k in ("model_id","diag_model_id","gpu_model","gpu_count","task",
                        "reference_curve_id","scan_group_id","ref_run_key","point_run_key",
                        "ref_paper_row_id","point_paper_row_id","C_ref","C_point","Q_ref","Q_point",
                        "rho_request","P_ref_total_W","P_point_total_W","k_power")}
                terms[value]=r["k_hat"]
                if value=="k_hat":
                    terms["api_support_status"]=r["api_support_status"]
                equal(x,(i,l,method),**terms)
    return dict(status="PASS",frozen_parquets=7,absolute_rows=abs_n,b3_rows=len(ids),ridge_rows=len(ids))


def identities(out):
    runs=load(out,"gpu_runs","paper_row_id")
    parents=load(out,"gpu_parents","level","paper_row_id")
    levels=load(out,"gpu_levels","level")
    calls=load(out,"artifact_absolute","level","paper_row_id")
    api=load(out,"artifact_ratio","pair_id")
    planning=load(out,"profile_grid","ref_id","rho")
    raw=load(out,"gpu_pairs","level","pair_id")
    cover=load(out,"gpu_coverage","level","service_mode")
    need(len(runs)==116 and set(levels)==set(LEVELS),"six levels")
    need(len(api)==415 and set(raw)==set(product(LEVELS,api)),"6 x 415")
    need(set(parents)==set(product(LEVELS,runs)) and set(calls)=={k for k,r in parents.items() if r["eligible"]=="True"},"eligible")
    need(set(cover)==set(product(LEVELS,("online_finite","online_timed","offline_batch"))),"modes")
    counter=Counter(c["status"] for c in api.values())
    need(counter==dict(zip(SUPPORTS,(330,50,24,11))),counter)
    for i,u in runs.items():
        key=json.loads(u["run_key"])
        equal(u,i,split="confirmatory",service_mode="online_finite",C=key["max_num_seqs"],model_id=key["model_id"],
              num_gpus=key["num_gpus"],gpu_model=key["gpu_model"],task=key["task"],num_request_repeats=key["num_request_repeats"])
        p=num(u["steady_state_energy_joules"])/num(u["steady_state_duration_seconds"])
        q=p/num(u["energy_per_token_joules"])
        equal(u,i,P_total_W=p,Q_tok_s=q,Q_est_req_s=q/num(u["avg_output_len"]))
    abs_w={}
    for (l,i),p in parents.items():
        valid=(l,i) in calls
        equal(p,(l,i),eligible=valid,model_id=runs[i]["model_id"])
        if valid:
            w=num(p["y_pred_total"])
            need(w>0,(l,i))
            equal(calls[l,i],(l,i),group_hat_W=w,frozen_W=w,diff_W=0,labels_in_X=False,
                  gpu_count=int(runs[i]["num_gpus"]),**{k:levels[l][k] for k in ("algorithm","fit_id","target_strategy")})
            abs_w[l,i]=w
        else:
            need(not p["y_pred_total"] and p["empty_features"],(l,i))
    samples={}
    for key,rc in api.items():
        root=raw["L1",key]
        ir,it=root["ref_paper_row_id"],root["point_paper_row_id"]
        r,t=runs[ir],runs[it]
        same=("task","model_id","scan_group_id","gpu_model","num_gpus","tensor_parallel","data_parallel","expert_parallel","seed")
        need(all(r[k]==t[k] for k in same) and key==ir+"_"+it,key)
        qr,qt=num(r["Q_est_req_s"]),num(t["Q_est_req_s"])
        pr,pt=num(r["P_total_W"]),num(t["P_total_W"])
        rho=qt/qr
        need(0<rho<1 and int(r["C"])>int(t["C"]) and min(pr,pt)>0,key)
        k,ridge=num(rc["offline_k"]),num(root["k_B1"])
        support=rc["status"]==OK
        equal(rc,key,ref_id=ir,info_mode="X",W_passed=False,api_k=k if support else None,rho=rho)
        need(rc["warning"] and k>0 and ridge>0,key)
        common=all((l,ir) in calls and (l,it) in calls for l in LEVELS)
        for l in LEVELS:
            o=raw[l,key]
            hr=abs_w.get((l,ir))
            ht=abs_w.get((l,it))
            matched=hr is not None and ht is not None
            fields=dict(C_ref=r["C"],C_point=t["C"],ref_run_key=r["run_key"],point_run_key=t["run_key"],
                    ref_paper_row_id=ir,point_paper_row_id=it,reference_curve_id="R_"+ir,model_id=r["model_id"],diag_model_id=r["model_id"],
                    scan_group_id=r["scan_group_id"],gpu_model=r["gpu_model"],task=r["task"],gpu_count=int(r["num_gpus"]),
                    rho_request=rho,rho_bin=LABELS[bisect_right((.1,.25,.5,.75,.9),rho)],k_power=pt/pr,k_hat=k,k_B1=ridge,
                    Q_ref=qr,Q_point=qt,P_ref_total_W=pr,P_point_total_W=pt,g_ref_hat_W=hr,g_point_hat_W=ht,
                    g_cond_W=k*pr,api_support_status=rc["status"],matched_both=matched,api_returnable=matched and support,
                    common_matched_both=common,common_api_returnable=common and support,is_rise=pt>pr,is_rise_hat=k>1,
                    repeat_count_changed=r["num_request_repeats"]!=t["num_request_repeats"],info_mode="X",formal=False,
                    fixed_arrival_transfer="not_yet_validated",cut_measured_W=pr-pt)
            need(bool(o["missing_absolute"])!=matched,(key,l))
            if matched:
                predictions=(hr,hr*rho,hr*k,pr*k,ht,hr*ridge)
                refterm=k*(hr-pr)
                ratio=pr*k-pt
                fields.update(g_comb_offline_W=hr*k,g_comb_supported_W=hr*k if support else None,
                              g_const_W=hr,g_linear_W=hr*rho,g_B1_W=hr*ridge,e_ref_W=refterm,e_ratio_W=ratio,
                              e_comb_W=refterm+ratio,sq_ref_W2=refterm**2,sq_ratio_W2=ratio**2,cross_W2=2*refterm*ratio,
                              cut_A2_W=hr-hr*k,cut_error_W=hr-hr*k-pr+pt)
                samples[l,key]=(predictions,pr,pt,refterm,ratio)
            else:
                fields.update(dict.fromkeys(("g_comb_offline_W","g_comb_supported_W","g_const_W","g_linear_W","g_B1_W",
                                             "e_ref_W","e_ratio_W","e_comb_W","sq_ref_W2","sq_ratio_W2","cross_W2","cut_A2_W","cut_error_W")))
            equal(o,(key,l),**fields)
    for l,(n,both,supported) in LEVELS.items():
        need(sum(u==l for u,i in calls)==n,l)
        need(sum(u==l for u,i in samples)==both and sum(u==l and api[i]["status"]==OK for u,i in samples)==supported,l)
        equal(levels[l],l,n_rows=n,n_both=both,n_supported=supported,total=415)
        for mode in ("online_finite","online_timed","offline_batch"):
            v=cover[l,mode]
            numbers=(415,both,supported,50,24,11,415-both) if mode=="online_finite" else (0,)*7
            equal(v,l,formal=False,info_mode="X",**dict(zip(("total","matched","n_supported","config_absent","rho_outside",
                                                            "rho_sparse","missing_absolute_n"),numbers)))
    need(len(planning)==12,"profiles")
    for ir in ("P0010","P0123"):
        for rho in (.1,.25,.5,.75,.9,1.):
            c,=[v for (key,r),v in planning.items() if key==ir and num(r)==rho]
            ref=abs_w["L1",ir]
            equal(c,(ir,rho),info_mode="P",level="L1",formal=False,measured_W_input=False,source="predicted",method="artifact",
                  reference_W=ref,model=runs[ir]["model_id"],gpu_count=int(runs[ir]["num_gpus"]),gpu_model=runs[ir]["gpu_model"],
                  transfer_validation_status="not_yet_validated",rho_origin="user_assumption",
                  regime="backlogged_reference" if rho==1 else "variable_load")
            if rho==1:
                equal(c,ir,k=1,G_group_W=ref,support_status="defined_reference_anchor")
            elif c["support_status"]==OK:
                need(num(c["k"])>0,ir)
                equal(c,ir,G_group_W=ref*num(c["k"]))
            else:
                need(c["support_status"] in SUPPORTS[1:] and c["reason"] and not c["k"] and not c["G_group_W"],ir)
    for i,a2,a3 in (("P0010_P0014",3058.6201,2867.4530),("P0123_P0130",706.6211,866.6271)):
        preds=samples["L1",i][0]
        need(abs(preds[2]-a2)<.0001 and abs(preds[3]-a3)<.0001 and api[i]["status"]==OK,i)
    return raw,samples,api,planning


def integer_weights(rows, weighting):
    """Implicit row duplication gives a common exact denominator for weighted P90."""
    if weighting=="pair":
        return [1]*len(rows)
    groups=defaultdict(set)
    refs=defaultdict(set)
    counts=Counter()
    for x in rows:
        m,g,c=x["model_id"],x["scan_group_id"],x["reference_curve_id"]
        groups[m].add(g)
        refs[m,g].add(c)
        counts[m,g,c]+=1
    denominators=[]
    for x in rows:
        m,g,c=x["model_id"],x["scan_group_id"],x["reference_curve_id"]
        denominators.append(len(groups)*len(groups[m])*len(refs[m,g])*counts[m,g,c])
    normal=lcm(*denominators)
    w=[normal//v for v in denominators]
    need(sum(w)==normal,"hierarchy weights")
    return w


def quantile90(errors,w):
    target=9*sum(w)
    cumulative=0
    for v,n in sorted(zip(errors,w)):
        cumulative+=10*n
        if cumulative>=target:
            return v
    raise ValueError("empty quantile")


def check(out):
    """Recompute all route/slice/weight metrics from the published input-level tables."""
    raw,samples,api,planning=identities(out)
    keys=("level","support","slice_by","slice_value","weighting")
    scores=load(out,"gpu_metrics",*keys,"route")
    terms=load(out,"gpu_decomposition",*keys)
    modes=("hierarchy","pair")
    common={i for i in api if all((l,i) in samples for l in LEVELS)}
    supported={i for i in api if api[i]["status"]==OK}
    need(len(common)==90 and len(common & supported)==78,"common support")
    populations=defaultdict(list)
    for i in api:
        populations["all","all"].append(i)
        for field in ("model_id","task","gpu_model","gpu_count","rho_bin","is_rise","repeat_count_changed","api_support_status"):
            populations[field,raw["L1",i][field]].append(i)
    # Each direction uses the corresponding anchor. Only A3 is allowed a measured reference.
    verified={}
    overall={}
    n_scores=n_terms=0
    for l in LEVELS:
        own={i for i in api if (l,i) in samples}
        sets={"offline":own,"supported":own&supported,"common_offline":common,"common_supported":common&supported,
              "added_offline":own-common,"added_supported":(own-common)&supported}
        for s,selected in sets.items():
            for (field,value),population in populations.items():
                if s.startswith("added_") and field!="all":
                    continue
                subset=[i for i in population if i in selected]
                rows=[raw[l,i] for i in subset]
                records=[samples[l,i] for i in subset]
                n=len(rows)
                counts=dict(n=n,total=len(population),answer_rate=n/len(population),
                            n_references=len({a["ref_paper_row_id"] for a in rows}),n_models=len({a["model_id"] for a in rows}),
                            n_groups=len({a["scan_group_id"] for a in rows}),
                            n_runs=len({a[k+"_paper_row_id"] for a in rows for k in ("ref","point")}))
                for weighting in modes:
                    header=(l,s,field,value,weighting)
                    w=integer_weights(rows,weighting) if n else []
                    def mean(v):
                        return fsum(x*f for x,f in zip(v,w,strict=True))/sum(w)
                    def cond(group,event):
                        denominator=sum(f for f,c in zip(w,group,strict=True) if c)
                        if not denominator:
                            return None
                        return sum(f for f,c,r in zip(w,group,event,strict=True) if c and r)/denominator
                    a2_abs=[abs(e[0][2]-e[2]) for e in records]
                    if field in ("all","model_id","is_rise"):
                        t=terms[header]
                        n_terms+=1
                        equal(t,header,**counts)
                        if not n:
                            need(not t["mse_A2_W2"],header)
                        else:
                            ca=[x*y<0 for _,_,_,x,y in records]
                            re=[x*y>0 for _,_,_,x,y in records]
                            equal(t,header,mae_ref_term_W=mean(abs(x[3]) for x in records),
                                  mae_ratio_term_W=mean(abs(x[4]) for x in records),bias_ref_term_W=mean(x[3] for x in records),
                                  bias_ratio_term_W=mean(x[4] for x in records),mse_ref_term_W2=mean(x[3]**2 for x in records),
                                  mse_ratio_term_W2=mean(x[4]**2 for x in records),cross_W2=mean(2*x[3]*x[4] for x in records),
                                  mse_A2_W2=mean(x*x for x in a2_abs),cancel_n=sum(ca),reinforce_n=sum(re),
                                  zero_n=n-sum(ca)-sum(re),cancel_share=mean(ca),reinforce_share=mean(re),
                                  cancellation_W=mean(abs(x[3])+abs(x[4])-abs(x[3]+x[4]) for x in records),
                                  A2_cost_vs_A3_W=mean(a2_abs)-mean(abs(x[4]) for x in records))
                    for j,route in enumerate(ROUTES):
                        k=header+(route,)
                        r=scores[k]
                        n_scores+=1
                        equal(r,k,**counts)
                        if not n:
                            need(all(not v for key,v in r.items() if key not in keys+("route",) and key not in counts),k)
                            continue
                        errors=[p[j]-pt for p,pr,pt,x,y in records]
                        ae=[abs(x) for x in errors]
                        lowers=[(pr if j==3 else p[0])-p[j] for p,pr,pt,x,y in records]
                        truth=[x[1]-x[2] for x in records]
                        diff=[a-b for a,b in zip(lowers,truth)]
                        pos=[x<0 for x in truth]
                        predicted=[x<0 for x in lowers]
                        hit=sum(a and b for a,b in zip(pos,predicted))
                        mae=mean(ae)
                        equal(r,k,mae_W=mae,bias_W=mean(errors),rmse_W=sqrt(mean(x*x for x in errors)),
                              p90_abs_W=quantile90(ae,w),max_abs_W=max(ae),
                              mape_pct=100*mean(x/r0[2] for x,r0 in zip(ae,records)),cut_mae_W=mean(abs(x) for x in diff),
                              cut_bias_W=mean(diff),mae_gain_to_A2_W=mae-mean(a2_abs),
                              A2_win_n=sum(a<b for a,b in zip(a2_abs,ae)),A2_loss_n=sum(a>b for a,b in zip(a2_abs,ae)),
                              actual_rise_n=sum(pos),predicted_rise_n=sum(predicted),true_rise_n=hit,
                              false_rise_n=sum(predicted)-hit,missed_rise_n=sum(pos)-hit,uncertain_n=lowers.count(0),
                              rise_recall=cond(pos,predicted),false_positive_rate=cond([not b for b in pos],predicted),
                              direction_hit_rate=mean(a*b>0 for a,b in zip(lowers,truth)))
                        if field=="all":
                            verified[l,s,weighting,route]=(n,mae)
                            if l=="L1" and route in ("A2","A3") and weighting=="hierarchy" and s in ("offline","supported"):
                                overall[s+"_"+route]=dict(mae_W=mae,n=n,true_rises=hit,rises=sum(pos),
                                                         false_rises=sum(predicted)-hit,uncertain=lowers.count(0))
    need(len(scores)==n_scores and len(terms)==n_terms,(len(scores),n_scores,len(terms),n_terms))
    need(abs(overall["offline_A3"]["mae_W"]-185.4834)<.0001 and
         abs(overall["supported_A3"]["mae_W"]-187.2323)<.0001,overall)
    shifts=load(out,"gpu_shift","level","support","weighting","route")
    need(len(shifts)==len(LEVELS)*2*2*len(ROUTES),"shift size")
    for k in product(LEVELS,("offline","supported"),modes,ROUTES):
        l,s,m,z=k
        full,v=verified[k]
        base,b=verified[l,"common_"+s,m,z]
        add,a=verified.get((l,"added_"+s,m,z),(0,None))
        equal(shifts[k],k,own_n=full,common_n=base,added_n=add,own_mae_W=v,common_mae_W=b,added_mae_W=a,shift_W=v-b)
    matched=load(out,"gpu_matched","level","support","weighting")
    need(len(matched)==len(LEVELS)*2*2,"matched size")
    for k in product(LEVELS,("offline","supported"),modes):
        l,s,m=k
        n,v=verified[l,s,m,"A2"]
        nl,ref=verified["L1",s,m,"A2"]
        rows=[raw["L1",i] for i in api if (l,i) in samples and (s=="offline" or i in supported)]
        w=integer_weights(rows,m)
        subset=fsum(z*abs(num(a["e_comb_W"])) for z,a in zip(w,rows))/sum(w)
        equal(matched[k],k,n=n,full_L1_n=nl,L1_full_W=ref,L1_identical_W=subset,own_mae_W=v,
              support_change_W=subset-ref,model_change_W=v-subset,net_change_W=v-ref)
    return dict(status="PASS",pairs=len(raw),joint_pairs=len(samples),metrics=n_scores,
                decomposition=n_terms,support_shift=len(shifts),matched=len(matched),L1=overall,
                API_supported=len(supported),profiles=len(planning),profiles_returned=sum(bool(x["k"]) for x in planning.values()))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--upstream",action="store_true")
    args=parser.parse_args()
    report=check(args.out)
    if args.upstream:
        report["upstream"]=check_upstream(args.out)
    print(json.dumps(report,ensure_ascii=False,indent=2))
