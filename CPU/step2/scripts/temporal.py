"""NLR CPU Step 2 task D. Integrate independently observed support only.

Times passed into the numerical core are seconds since the start of an
event-defined window. Power columns are W. No reader of historical models.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "01_data"
OUT = ROOT / "04_temporal_analysis"
PROFILES = OUT / "multiscale_profiles"
PROTOCOL = ROOT / "00_protocol/temporal_protocol.json"
P = json.loads(PROTOCOL.read_text(encoding="utf-8-sig"))
SCALES = P["grid"]["scales_s"]
COVERAGE = P["grid"]["coverage"]
MIN_BINS = P["grid"]["minimum_bins"]
NA = np.nan
EPS = 1e-8
Q = [5, 10, 25, 50, 75, 90, 95]
INDEX = ["run_id","window_id","family","session_id","host_id","window_type","is_primary","label_status"]


def require(value, why):
    if not value:
        raise ValueError(why)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save_csv(frame, name):
    frame.to_csv(OUT / name, index=False, encoding="utf-8-sig")


def div(a, b):
    return a / b if np.isfinite(b) and b > 0 else NA


def quantiles(x, w, percentages=Q):
    """Left inverse of the actual covered-time empirical CDF."""
    x, w = np.asarray(x, dtype=float), np.asarray(w, dtype=float)
    good = np.isfinite(x) & np.isfinite(w) & (w > 0)
    if not good.any():
        return np.full(len(percentages), NA)
    x, w = x[good], w[good]
    order = np.argsort(x, kind="stable")
    cumulative = np.cumsum(w[order])
    i = np.searchsorted(cumulative, np.asarray(percentages) * cumulative[-1] / 100)
    return x[order[np.minimum(len(order)-1, i)]]


def mean(x, w):
    return div(np.sum(x * w), np.sum(w))


@dataclass(frozen=True)
class Signal:
    """Disjoint measured half-open intervals. Holes are absent, never filled."""
    left: np.ndarray
    right: np.ndarray
    watts: np.ndarray

    def __post_init__(self):
        for key in ("left", "right", "watts"):
            object.__setattr__(self, key, np.asarray(getattr(self, key), dtype=float))
        if self.watts.ndim == 1:
            object.__setattr__(self, "watts", self.watts.reshape(-1, 1))
        require(self.left.ndim == self.right.ndim == 1 and self.watts.ndim == 2 and
                len(self.left) == len(self.right) == len(self.watts), "Malformed signal")
        require(np.isfinite(self.watts).all() and (self.watts >= 0).all(), "Invalid recorded power")
        require(np.isfinite(self.left).all() and np.isfinite(self.right).all() and
                np.all(self.right > self.left) and np.all(self.left[1:] >= self.right[:-1]),
                "Nonmonotone or overlapping signal support")

    @property
    def dt(self):
        return self.right-self.left

    @property
    def energy(self):
        return np.sum(self.watts*self.dt[:,None], axis=0)

    def clip(self, start, end):
        require(end > start, "Invalid event interval")
        a, b = np.searchsorted(self.right, start, side="right"), np.searchsorted(self.left, end)
        return Signal(np.maximum(self.left[a:b], start)-start,
                      np.minimum(self.right[a:b], end)-start, self.watts[a:b])

    def integral_at(self, cuts):
        """Elapsed covered s, then joules, strictly before each cut."""
        cuts = np.asarray(cuts)
        j = np.searchsorted(self.right, cuts, side="right")
        if not len(self.left):
            return np.zeros((len(cuts), self.watts.shape[1]+1))
        values = np.column_stack((np.ones(len(self.left)), self.watts))
        total = np.vstack([np.zeros(values.shape[1]), np.cumsum(values*self.dt[:,None], axis=0)])
        prev = np.minimum(j, len(self.left)-1)
        elapsed = np.where(j < len(self.left), np.maximum(0, cuts-self.left[prev]), 0)
        return total[j] + elapsed[:,None] * values[prev]

    def intersect(self, other):
        """Overlap split at every genuine sample boundary in either stream."""
        cuts = np.unique(np.concatenate((self.left, self.right, other.left, other.right)))
        a, b = cuts[:-1], cuts[1:]
        i = np.searchsorted(self.left, a, side="right")-1
        j = np.searchsorted(other.left, a, side="right")-1
        k = (i >= 0) & (j >= 0)
        i, j, a, b = i[k], j[k], a[k], b[k]
        keep = (self.right[i] >= b) & (other.right[j] >= b)
        return Signal(a[keep], b[keep], np.column_stack((self.watts[i[keep]],other.watts[j[keep]])))


@dataclass(frozen=True)
class Bins:
    left: np.ndarray
    right: np.ndarray
    covered: np.ndarray
    joules: np.ndarray
    width: float | None

    @property
    def dt(self):
        return self.right-self.left

    @property
    def full_width(self):
        return np.ones(len(self.left), dtype=bool) if self.width is None else self.dt >= self.width-EPS

    @property
    def coverage(self):
        return np.minimum(1.0, self.covered/self.dt)

    @property
    def watts(self):
        return np.divide(self.joules, self.covered[:,None], out=np.full_like(self.joules, NA),
                         where=self.covered[:,None] > EPS)

    def valid(self, threshold=COVERAGE):
        return self.full_width & (self.covered+EPS >= self.dt*threshold) & (self.covered>EPS)

    def contiguous(self, boundaries=()):
        """Eligible adjacent bins; no gap inside, between or across a known stage."""
        full = self.valid(1.)
        k = full[1:] & full[:-1] & (np.abs(self.left[1:]-self.right[:-1]) <= EPS)
        for t in boundaries:
            k &= ~((self.left[:-1] < t-EPS) & (self.right[1:] > t+EPS))
        return k

    def profile(self, channels):
        valid = self.valid()
        d = dict(bin_id=np.arange(len(valid)),t0_s=self.left,t1_s=self.right,
                 covered_s=self.covered,coverage=self.coverage,full_width=self.full_width,
                 valid=valid,eligible_distribution=valid & (valid.sum() >= MIN_BINS),
                 coverage_conditional=self.covered+EPS < self.dt)
        for i, name in enumerate(channels):
            d[name+"_W"]=self.watts[:,i]
            d[name+"_J"]=self.joules[:,i]
        return pd.DataFrame(d)


def aggregate(s, duration, width=None, minimum_period=0.):
    require(duration > 0 and np.isfinite(duration), "Nonpositive window duration")
    require(np.all(s.left >= -EPS) and np.all(s.right <= duration+EPS), "Clip source to the window first")
    if width is None:
        return Bins(s.left, s.right, s.dt, s.dt[:,None]*s.watts, None)
    require(width > 0 and width+EPS >= minimum_period, "No upsampling")
    count = int(np.floor((duration+EPS)/width))
    cuts = np.arange(count+1, dtype=float)*width
    if duration > cuts[-1]+EPS:
        cuts = np.r_[cuts, duration]
    else:
        cuts[-1] = duration
    integrals = np.diff(s.integral_at(cuts), axis=0)
    require(np.all(integrals[:,0] >= -EPS) and np.all(integrals[:,0] <= np.diff(cuts)+EPS),
            "Coverage outside elapsed time")
    return Bins(cuts[:-1],cuts[1:],integrals[:,0],integrals[:,1:],width)


def restricted(s, bins):
    """Reconstruct raw support contained in the accepted target bins."""
    v = bins.valid()
    if bins.width is None:
        return Signal(s.left[v],s.right[v],s.watts[v])
    # Fast path when the only discarded support is an incomplete tail.
    n=int(v.sum())
    if not n:
        return np.zeros_like(s.left)
    if v[:n].all():
        return np.maximum(0,np.minimum(s.right,bins.right[n-1])-s.left)
    selected = Signal(bins.left[v],bins.right[v],np.ones(v.sum()))
    elapsed = (selected.integral_at(s.right)-selected.integral_at(s.left))[:,0]
    require(np.all(elapsed >= -EPS) and np.all(elapsed <= s.dt+EPS), "Matched support drift")
    return np.where(elapsed>EPS,elapsed,0.)


def balance(s, bins, channels):
    """Independent native-segment weighting vs bin integration, including holes and tails."""
    valid = bins.valid()
    wt = s.dt if bins.width is None else restricted(s,bins)
    raw = np.sum(s.watts * wt[:,None],axis=0)
    binned = np.sum(bins.watts[valid] * bins.covered[valid,None],axis=0)
    raw_all, all_bins = s.energy, bins.joules.sum(axis=0)
    if (abs(s.dt.sum()-bins.covered.sum()) > 1e-7+1e-8*s.dt.sum() or
        abs(wt.sum()-bins.covered[valid].sum()) > 1e-7+1e-8*wt.sum()):
        raise ValueError("Inconsistent covered seconds")
    if not (np.all(np.abs(raw-binned)<=1e-6+1e-8*np.abs(raw)) and
            np.all(np.abs(raw_all-all_bins)<=1e-6+1e-8*np.abs(raw_all))):
        raise ValueError("Inconsistent energy")
    return wt,[dict(channel=c,observed_s=s.dt.sum(),used_s=wt.sum(),raw_all_J=raw_all[i],
                    binned_all_J=all_bins[i],raw_used_J=raw[i],binned_used_J=binned[i],
                    abs_error_all_J=abs(raw_all[i]-all_bins[i]),abs_error_used_J=abs(raw[i]-binned[i]))
               for i,c in enumerate(channels)]


def support_status(n):
    if n>=MIN_BINS:
        return "distribution"
    return "endpoints_only" if n>=2 else "mean_only" if n else "no_qualified_bins"


def distribution(x,w):
    """x and w are power and time on the accepted window support."""
    k=(w>EPS)&np.isfinite(x)
    x,w=x[k],w[k]
    n = len(x)
    mu = mean(x,w)
    out=dict(n_bins=n,used_s=w.sum(),status=support_status(n),mean_W=mu,
             first_W=x[0] if n>=2 else NA,last_W=x[-1] if n>=2 else NA,
             endpoint_change_W=x[-1]-x[0] if n>=2 else NA)
    if n<MIN_BINS:
        return out
    q = quantiles(x,w)
    out.update({f"p{p}_W":v for p,v in zip(Q,q)})
    sd = np.sqrt(mean((x-mu)**2,w))
    out.update(std_W=sd,cv=div(sd,mu),median_W=q[3],minimum_W=x.min(),maximum_W=x.max(),
               p95_p5_W=q[-1]-q[0],p95_p5_relative=div(q[-1]-q[0],mu),
               range_W=x.max()-x.min(),range_relative=div(x.max()-x.min(),mu),
               peak_mean=div(x.max(),mu),p95_mean=div(q[-1],mu))
    for prefix,center in (("oracle_mean",mu),("oracle_median",q[3])):
        a=np.abs(x-center)
        out[prefix+"_mae_W"]=mean(a,w)
        out[prefix+"_mae_relative"]=div(mean(a,w),mu)
        out[prefix+"_p95_abs_W"]=quantiles(a,w,[95])[0]
        out[prefix+"_rmse_W"]=np.sqrt(mean(a*a,w))
    return out


def ramps(bins,channel=0,boundaries=()):
    k=bins.contiguous(boundaries) if bins.valid().sum()>=MIN_BINS else np.zeros(max(0,len(bins.left)-1),bool)
    dx = np.diff(bins.watts[:,channel])[k]
    dt = np.diff((bins.left+bins.right)*.5)[k]
    out = dict(n_adjacent=len(dx),n_positive=(dx>0).sum(),n_negative=(dx<0).sum())
    for unit, d in (("W",dx),("Wps",dx/dt)):
        for name, x, sign in (("up",d[d>0],1),("down",-d[d<0],-1),("abs",np.abs(d),1)):
            out[f"{name}_p95_{unit}"]=sign*quantiles(x,np.ones(len(x)),[95])[0]
            out[f"{name}_max_{unit}"]=sign*x.max() if len(x) else NA
        out[f"abs_max_{unit}_t_s"]=bins.left[1:][k][np.argmax(np.abs(d))] if len(d) else NA
    return out


def rank_mass(x,w):
    _,i=np.unique(x,return_inverse=True)
    mass=np.bincount(i,weights=w)
    return (np.cumsum(mass)-.5*mass)[i]


def coeff(c,g,w):
    """Duration-weighted C-on-G slope and correlations, with near-constant guard."""
    n=len(c)
    info=dict(n_pairs=n,paired_s=w.sum(),pearson=NA,spearman=NA,slope_W_per_W=NA,
              per100_W=NA,per1000_W=NA)
    if n<MIN_BINS:
        return dict(info,reason="too_few_bins")
    spans=[]
    for name,x in [("cpu",c),("gpu",g)]:
        span=np.ptp(x)
        minimum=max(P["association"]["min_span_W"],
                    P["association"]["min_span_fraction"]*abs(quantiles(x,w,[50])[0]))
        info[name+"_range_W"]=span
        info[name+"_min_range_W"]=minimum
        if span<minimum:
            spans.append(name)
    if spans:
        return dict(info,reason="near_constant_"+"_".join(spans))
    def corr(y,x):
        a,b=y-mean(y,w),x-mean(x,w)
        cov=np.sum(w*a*b)
        vg=np.sum(w*b*b)
        return div(cov,np.sqrt(vg*np.sum(w*a*a))),div(cov,vg)
    r,b=corr(c,g)
    rho,_=corr(rank_mass(c,w),rank_mass(g,w))
    return dict(info,reason="ok",pearson=r,spearman=rho,
                slope_W_per_W=b,per100_W=b*100,per1000_W=b*1000)


def pair_stats(bins,allow_delta):
    mask=bins.valid()
    c,g=bins.watts[mask].T
    w=bins.covered[mask]
    result=coeff(c,g,w)
    ok=(c+g)>0
    result.update(delta_allowed=allow_delta,n_positive=ok.sum(),
                  delta_mean=NA,delta_median=NA,delta_p95=NA,delta_max=NA,oracle_center_W=mean(c,w))
    if allow_delta and ok.sum()>=MIN_BINS:
        delta=np.abs(c[ok]-mean(c,w))/(c[ok]+g[ok])
        p50,p95=quantiles(delta,w[ok],[50,95])
        result.update(delta_mean=mean(delta,w[ok]),delta_median=p50,delta_p95=p95,delta_max=delta.max())
    return result



def lag_curve(bins,authorized,active,boundaries=()):
    step=bins.width
    limit=P["lag"]["seconds"]
    if not active or not authorized or step is None or step>limit:
        reason=("outside_active" if not active else "sync_not_verified" if not authorized
                else "irregular_grid" if step is None else "scale_above_5s")
        return [dict(lag_s=NA,reason=reason,n_pairs=0,pearson=NA,peak=False)]
    fine=bins.valid(1.)
    segment=np.cumsum(np.r_[True,~bins.contiguous(boundaries)])
    count=int(np.floor(limit/step))
    minimum=max(P["lag"]["min_pairs"],int(np.ceil(fine.sum()*P["lag"]["min_fraction"])))
    results=[]
    for off in range(-count,count+1):
        i=np.arange(max(0,-off),min(len(fine),len(fine)-off))
        j=i+off
        k=fine[i]&fine[j]&(segment[i]==segment[j])
        n=k.sum()
        if n<minimum:
            item=dict(n_pairs=n,paired_s=n*step,reason="too_few_overlaps",pearson=NA)
        else:
            item=coeff(bins.watts[i[k],0],bins.watts[j[k],1],np.full(n,step))
        results.append(dict(item,lag_s=off*step,minimum_pairs=minimum,peak=False))
    good=[r for r in results if np.isfinite(r["pearson"])]
    if good:
        max(good,key=lambda r:(r["pearson"],-abs(r["lag_s"]),-r["lag_s"]))["peak"]=True
    return results


# Frozen before the task A cohort gate was released.
PROTOCOL_SHA="eec4a39d82fa61fc2eea8433d508b5f089c3a12e653278fec7bcde81486787ea"
EXTRA_WINDOWS={"startup","interior_80pct","entire_observed","system_idle","loaded_idle","cpu_stress"}
ACTIVE={"inference_active","supply_active","steady_candidate","interior_80pct"}
SCALE_ORDER=["native"]+[f"{s}s" for s in SCALES]
GROUP=["family","label_status","window_type","is_primary","stream","scale"]


def raw_path(session_id,what):
    return DATA/"timeseries"/f"{session_id}_{what}.parquet"


def signals(session_id):
    raw={}
    for stream in ("cpu","gpu"):
        table=pd.read_parquet(raw_path(session_id,stream),columns=["t0_s","t1_s","valid",stream+"_W"])
        valid=table.valid.eq(True)
        a=table.loc[valid]
        raw[stream]=Signal(a.t0_s.to_numpy(),a.t1_s.to_numpy(),a[stream+"_W"].to_numpy())
    return raw


def windows():
    require(digest(PROTOCOL)==PROTOCOL_SHA,"Temporal protocol changed")
    for name in ["measurement_gate.json","cohort_manifest.json"]:
        gate=json.loads((DATA/name).read_text(encoding="utf-8-sig"))
        require(bool(gate),f"No task A gate in {name}")
    w=pd.read_parquet(DATA/"window_power.parquet")
    require(not w.duplicated(["run_id","window_id"]).any(),"Duplicate run-window")
    require(w.groupby("run_id").session_id.nunique().max()==1,"A run cannot span sessions")
    require(not w[w.is_primary].run_id.duplicated().any(),"Multiple primary windows per run")
    return w


def included(w):
    return w.eligible_cpu.eq(True) & (w.is_primary.eq(True)|w.window_type.isin(EXTRA_WINDOWS))


def event_limits(w):
    """A sensitivity trim is not itself evidence of a physical transition."""
    events={}
    for rid,f in w[w.window_type.ne("interior_80pct")].groupby("run_id"):
        ends=np.r_[f.start_s.to_numpy(dtype=float),f.end_s.to_numpy(dtype=float)]
        events[rid]=np.unique(ends[np.isfinite(ends)])
    return events


def coverage_row(key,b,duration):
    valid=b.valid()
    return dict(key,duration_s=duration,n_intervals=len(b.left),n_full_width=b.full_width.sum(),
                n_bins=valid.sum(),n_complete=b.valid(1.).sum(),n_at_90=b.valid(.90).sum(),n_at_95=valid.sum(),
                n_at_100=b.valid(1.).sum(),status=support_status(valid.sum()),
                n_conditional_bins=(valid&~b.valid(1.)).sum(),covered_s=b.covered.sum(),
                used_s=b.covered[valid].sum(),lost_s=max(0,duration-b.covered.sum()),
                tail_s=0. if b.width is None else b.dt[~b.full_width].sum(),
                used_fraction=b.covered[valid].sum()/duration)


class ProfileWriter:
    """Write columnar blocks without holding all high-frequency sessions in RAM."""
    def __init__(self,stream):
        self.path=PROFILES/f"{stream}.parquet"
        self.data=[]
        self.writer=None

    def add(self,key,bins,channels,allow):
        valid=bins.valid()
        n=len(valid)
        data={k:np.full(n,key[k],dtype=object) for k in ["run_id","window_id","family","label_status","session_id","scale"]}
        data["scale_s"]=np.full(n,key["scale_s"])
        data.update(bin_id=np.arange(n,dtype=np.int32),t0_s=bins.left,t1_s=bins.right,
                    covered_s=bins.covered,coverage=bins.coverage,full_width=bins.full_width,
                    valid=valid,eligible_distribution=valid & (valid.sum()>=MIN_BINS),
                    coverage_conditional=bins.covered+EPS < bins.dt,
                    delta_allowed=np.repeat(bool(allow),n))
        for i,c in enumerate(channels):
            data[c+"_W"]=bins.watts[:,i]
            data[c+"_J"]=bins.joules[:,i]
        self.data.append(data)
        if len(self.data)>=250:
            self.flush()

    def flush(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        if not self.data:
            return
        columns={k:np.concatenate([d[k] for d in self.data]) for k in self.data[0]}
        table=pa.Table.from_pydict(columns)
        if self.writer is None:
            self.writer=pq.ParquetWriter(self.path,table.schema,compression="zstd")
        self.writer.write_table(table)
        self.data.clear()

    def close(self):
        self.flush()
        if self.writer:
            self.writer.close()


def numeric(w):
    PROFILES.mkdir(parents=True,exist_ok=True)
    metrics,ramps_out,quality,matched,pair,lag,energy=[],[],[],[],[],[],[]
    writers={s:ProfileWriter(s) for s in ["cpu","gpu","paired"]}
    event_map=event_limits(w)
    w=w[included(w)]
    require(not w.empty,"No eligible windows. A blocked cohort does not authorize time series.")
    require(not w.label_status.isin(["unresolved","invalid","missing","blocked"]).any(),"Blocked measurement")
    for sid,ws in w.groupby("session_id",sort=True):
        raw=signals(sid)
        nominal={k:np.median(np.diff(x.left)) for k,x in raw.items()}
        require(all(np.isfinite(v) and 0<v<1 for v in nominal.values()),"Unsupported sampling period")
        for ri,r in enumerate(ws.itertuples()):
            if ri%300==0:
                print(sid,ri,"/",len(ws),flush=True)
            duration=r.end_s-r.start_s
            require(duration>EPS,"Nonpositive event window")
            ids={k:getattr(r,k) for k in INDEX}
            bounds=event_map.get(r.run_id,np.array([]))-r.start_s
            bounds=bounds[(bounds>EPS)&(bounds<duration-EPS)]
            ss={"cpu":raw["cpu"].clip(r.start_s,r.end_s)}
            if r.eligible_pair:
                ss["gpu"]=raw["gpu"].clip(r.start_s,r.end_s)
                ss["paired"]=ss["cpu"].intersect(ss["gpu"])
                require(len(ss["paired"].left)>0,"Pairing without shared support")
                common=ss["paired"].energy/ss["paired"].dt.sum()
                require(np.allclose(common,[r.cpu_W,r.gpu_W],atol=1e-6,rtol=1e-8),
                        f"Task A vs D shared-time mean mismatch: {r.window_id}")
            for stream,s in ss.items():
                ispair=stream=="paired"
                channels=["cpu","gpu"] if ispair else [stream]
                raw_summary=None
                allow=bool(getattr(r,"delta_allowed",True)) and ispair
                for width in ([None]+SCALES):
                    key=dict(ids,stream=stream,scale=f"{width}s" if width else "native",
                             scale_s=float(width) if width else float(nominal.get(stream,NA)))
                    if ispair and width is None:
                        reason="no_subsecond_joint_resolution"
                        quality.append(dict(key,duration_s=duration,n_bins=0,status=reason))
                        pair.append(dict(key,n_pairs=0,reason=reason))
                        lag.append(dict(key,lag_s=NA,peak=False,reason=reason,n_pairs=0))
                        continue
                    b=aggregate(s,duration,width,1. if ispair else nominal[stream])
                    wt,checks=balance(s,b,channels)
                    energy.extend({**key,**row} for row in checks)
                    quality.append(coverage_row(key,b,duration))
                    writers[stream].add(key,b,channels,allow)
                    if ispair:
                        pair.append(dict(key,**pair_stats(b,allow)))
                        active=r.window_type in ACTIVE
                        authorized=bool(getattr(r,"lag_eligible",False))
                        lag.extend({**key,**x} for x in lag_curve(b,authorized,active,bounds))
                    else:
                        ok=b.valid()
                        rmp=ramps(b,boundaries=bounds)
                        ramps_out.append(dict(key,**rmp))
                        row=distribution(b.watts[ok,0],b.covered[ok])
                        if width is None:
                            raw_summary=row
                        row.update({k:v for k,v in rmp.items() if k in ("abs_p95_W","abs_p95_Wps","abs_max_W","abs_max_Wps")})
                        metrics.append(dict(key,**row))
                        if width and ok.sum()>=MIN_BINS:
                            native=raw_summary if np.array_equal(wt,s.dt) else distribution(s.watts[:,0],wt)
                            require(native["status"]=="distribution","Too few raw samples")
                            require(np.isclose(native["mean_W"],row["mean_W"],atol=1e-6,rtol=1e-8),
                                    "Different support in matched comparison")
                            comp=dict(key,n_bins=row["n_bins"],n_native=native["n_bins"],used_s=row["used_s"])
                            for k in ("mean_W","std_W","cv","p95_p5_W","p95_p5_relative","oracle_mean_mae_W",
                                      "oracle_mean_p95_abs_W","oracle_mean_rmse_W"):
                                comp["native_"+k]=native[k]
                                comp["target_"+k]=row[k]
                                comp["change_"+k]=row[k]-native[k]
                            matched.append(comp)
    for writer in writers.values():
        writer.close()
    for rows,name in ((energy,"energy_consistency.csv"),(ramps_out,"ramp_metrics.csv"),
                      (pair,"temporal_cpu_gpu_association.csv"),(lag,"lag_diagnostics.csv"),(quality,"scale_coverage.csv")):
        save_csv(pd.DataFrame(rows),name)
    pd.DataFrame(metrics).to_parquet(OUT/"temporal_metrics.parquet",index=False)
    pd.DataFrame(matched).to_parquet(OUT/"matched_windows.parquet",index=False)
    save_csv(pd.DataFrame([dict(row._asdict()) for row in w[INDEX].itertuples(index=False)]),"window_index.csv")
    print("Windows:",len(w),"metrics:",len(metrics),"pair rows:",len(pair),flush=True)



def outer_weights(t,mode):
    if mode=="run":
        return np.ones(len(t))
    if mode=="session":
        return 1./t.groupby("session_id",dropna=False).run_id.transform("size").to_numpy()
    raise ValueError(mode)


def summarize_cells(d,fields,eligible,count_field="n_bins",extras=None):
    """Retain every support cell, including empty target scales."""
    result=[]
    for keys,f in d.groupby(GROUP,dropna=False,sort=True):
        g=f[eligible(f)]
        for method in ("run","session"):
            row=dict(zip(GROUP,keys))
            row.update(weighting=method,n_candidates=f.run_id.nunique(),n_runs=g.run_id.nunique(),
                       n_sessions=g.session_id.nunique(),n_bins=int(g[count_field].sum()),
                       n_with_any=int((f[count_field]>0).sum()))
            if extras is not None:
                row.update(extras(f,g))
            for field in fields:
                if field not in g:
                    continue
                l=g[np.isfinite(g[field])]
                row[field+"_n"]=len(l)
                x=l[field].to_numpy()
                w=outer_weights(l,method)
                row[field+"_mean"]=mean(x,w)
                for q,v in zip((10,50,90,95),quantiles(x,w,[10,50,90,95])):
                    row[field+f"_p{q}"]=v
            result.append(row)
    return pd.DataFrame(result)


def summary_tables():
    metrics=pd.read_parquet(OUT/"temporal_metrics.parquet")
    matched=pd.read_parquet(OUT/"matched_windows.parquet")
    assoc=pd.read_csv(OUT/"temporal_cpu_gpu_association.csv")
    lag=pd.read_csv(OUT/"lag_diagnostics.csv")
    for col in ("paired_s","pearson"):
        if col not in lag:
            lag[col]=NA
    main_fields=["mean_W","std_W","cv","p95_p5_W","p95_p5_relative","range_W","range_relative",
                 "peak_mean","p95_mean","abs_p95_W","abs_p95_Wps","abs_max_W","abs_max_Wps",
                 "oracle_mean_mae_W","oracle_mean_mae_relative","oracle_mean_p95_abs_W",
                 "oracle_mean_rmse_W","oracle_median_mae_W"]
    all_rows=summarize_cells(metrics,main_fields,lambda x:x.status.eq("distribution"),
                    extras=lambda f,g:dict(n_endpoints_only=f.status.eq("endpoints_only").sum(),
                                           n_mean_only=f.status.eq("mean_only").sum(),
                                           n_zero=f.n_bins.eq(0).sum()))
    save_csv(all_rows,"scale_summary_all.csv")
    keys=GROUP+["run_id","session_id","window_id"]
    comp=metrics[~metrics.scale.eq("native")][keys+["n_bins"]].merge(
        matched.drop(columns=["n_bins"]),on=keys,how="left",validate="one_to_one")
    fields=[k for k in comp if k.startswith(("native_","target_","change_"))]
    save_csv(summarize_cells(comp,fields,lambda x:x.n_native.notna()),"scale_summary_matched.csv")
    r_fields=["pearson","spearman","slope_W_per_W","per100_W","per1000_W","cpu_range_W","gpu_range_W",
              "delta_mean","delta_median","delta_p95","delta_max"]
    sm=summarize_cells(assoc,r_fields,lambda x:x.n_pairs.ge(MIN_BINS),"n_pairs",
           extras=lambda f,g:dict(n_identified=g.pearson.notna().sum(),n_low_span=g.reason.str.startswith("near_constant").sum()))
    save_csv(sm,"association_summary.csv")
    refs=lag.drop_duplicates(keys)[keys].copy()
    zero=lag[lag.lag_s.eq(0)][keys+["pearson","n_pairs","paired_s"]].rename(columns={"pearson":"r_zero"})
    pk=lag[lag.peak][keys+["pearson","lag_s","paired_s"]].rename(columns={"pearson":"r_peak","paired_s":"peak_s"})
    mrg=refs.merge(zero,on=keys,how="left",validate="one_to_one").merge(pk,on=keys,how="left",validate="one_to_one")
    mrg["r_diff"]=mrg.r_peak-mrg.r_zero
    save_csv(summarize_cells(mrg,["r_zero","r_peak","lag_s","r_diff","peak_s"],
                             lambda x:x.r_zero.notna() & x.r_peak.notna(),"n_pairs"),"lag_summary.csv")
    fractions=[]
    for d,fields,filter_fn in [
            (metrics[metrics.stream.eq("cpu")],
             [("cv","cv"),("oracle_mean_mae_W","mae_W"),("oracle_mean_mae_relative","relative_mae")],
             lambda x:x.n_bins.ge(MIN_BINS)),
            (assoc,[("delta_mean","delta_shape")],lambda x:x.n_pairs.ge(MIN_BINS))]:
        for k,g in d.groupby(GROUP,sort=True,dropna=False):
            for field,target in fields:
                x=g[filter_fn(g)&np.isfinite(g[field])]
                for method in ("run","session"):
                    w=outer_weights(x,method)
                    for threshold in P["sensitivity"][target]:
                        fractions.append(dict(**dict(zip(GROUP,k)),weighting=method,metric=field,
                            threshold=threshold,n_candidates=len(g),n_runs=len(x),n_sessions=x.session_id.nunique(),
                            n_pass=x[field].le(threshold).sum(),fraction=mean(x[field].le(threshold).to_numpy(),w)))
    save_csv(pd.DataFrame(fractions),"shape_thresholds.csv")


def representative_cases(w):
    """Ranks only for planned cases. Outcome-ranked diagnostics are explicit."""
    columns=INDEX+["scan_group_id","demand","dataset","seed","repeat","lambda_config","start_s","end_s"]
    x=w[included(w)].sort_values(["family","scan_group_id","run_id"],kind="stable").copy()
    x["scan_group_id"]=x.scan_group_id.fillna("unresolved")
    x["coordinate"]=pd.to_numeric(x.demand,errors="coerce")
    y=x[x.is_primary]
    entries=[]
    def add(r,kind,reason,observed=NA):
        item={k:r.get(k,NA) for k in columns}
        item.update(case_type=kind,rule=reason,criterion_value=observed)
        entries.append(item)
    for family,g in y.groupby("family"):
        known=g[np.isfinite(g.coordinate)]
        pick=known.groupby("scan_group_id").coordinate.nunique().sort_values(ascending=False,kind="stable")
        gids=pick.index if family=="rate" else pick.index[:1]
        for gid in gids:
            f=known[known.scan_group_id==gid]
            levels=np.unique(f.coordinate)
            for name,level in zip(("low","middle","high"),[levels[0],levels[(len(levels)-1)//2],levels[-1]]):
                add(f[f.coordinate.eq(level)].iloc[0],"planned",name)
            if family!="rate":
                for i in sorted(range(len(levels)),key=lambda idx:(abs(idx-(len(levels)-1)/2),idx)):
                    r=f[f.coordinate.eq(levels[i])]
                    if len(r)>=2:
                        add(r.iloc[0],"planned","repeat_first")
                        add(r.iloc[1],"planned","repeat_second")
                        break
        special=g[~np.isfinite(g.coordinate)]
        if len(special):
            add(special.iloc[0],"planned","special_or_unresolved_coordinate")
    for state,g in x[x.window_type.isin(["system_idle","loaded_idle","cpu_stress","startup"])].groupby(["family","window_type"]):
        add(g.iloc[0],"planned",state[1])
    stats=pd.read_parquet(OUT/"temporal_metrics.parquet")
    a=stats[stats.stream.eq("cpu")&stats.scale.eq("native")&stats.is_primary&stats.status.eq("distribution")]
    b=y.merge(a[["run_id","window_id","cv","abs_max_Wps","range_W"]],on=["run_id","window_id"],validate="one_to_one")
    for _,g in b.groupby("family"):
        for field,reason,ascending in (("cv","high_cv",False),("cv","low_cv",True),
                                       ("abs_max_Wps","max_ramp",False),("range_W","max_span",False)):
            t=g[np.isfinite(g[field])].sort_values([field,"run_id"],ascending=[ascending,True])
            if len(t):
                add(t.iloc[0],"post_hoc_extreme",reason,t.iloc[0][field])
    result=pd.DataFrame(entries)
    result["case_id"]=result.groupby(["run_id","window_id"],sort=False).ngroup().map(lambda x:f"D{x+1:02d}")
    save_csv(result,"representative_case_registry.csv")
    return result


def _process_part(args):
    global OUT, PROFILES
    import pyarrow as pa
    pa.set_cpu_count(1)
    pa.set_io_thread_count(1)
    w, path=args
    old=(OUT,PROFILES)
    try:
        OUT,PROFILES=path,path/"multiscale_profiles"
        numeric(w)
    finally:
        OUT,PROFILES=old
    return str(path)


def by_session(w,jobs):
    """Separate process per batch of whole runs. Never split a run or stack sessions."""
    from concurrent.futures import ProcessPoolExecutor
    import tempfile
    import pyarrow.parquet as pq
    import os
    os.environ["OPENBLAS_NUM_THREADS"]="1"
    os.environ["OMP_NUM_THREADS"]="1"
    PROFILES.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT,prefix=".parts_") as folder:
        batches=[]
        for _,group in w[included(w)].groupby("session_id"):
            keys=group.run_id.unique()
            for ids in np.array_split(keys,max(1,int(np.ceil(len(group)/750)))):
                batches.append((group[group.run_id.isin(ids)].copy(),Path(folder)/str(len(batches))))
        require(len(batches),"No time-eligible windows")
        if jobs>1:
            with ProcessPoolExecutor(max_workers=jobs) as pool:
                list(pool.map(_process_part,batches))
        else:
            for batch in batches:
                _process_part(batch)
        folders=[path for _,path in batches]
        for p in folders[0].glob("*.csv"):
            df=pd.concat([pd.read_csv(f/p.name,float_precision="round_trip") for f in folders],ignore_index=True)
            save_csv(df,p.name)
            del df
        for p in folders[0].glob("*.parquet"):
            df=pd.concat([pd.read_parquet(f/p.name) for f in folders],ignore_index=True)
            df.to_parquet(OUT/p.name,index=False)
            del df
        for stream in ("paired","cpu","gpu"):
            source=[f/"multiscale_profiles"/f"{stream}.parquet" for f in folders]
            source=[p for p in source if p.is_file()]
            if not source:
                continue
            with pq.ParquetWriter(PROFILES/source[0].name,pq.read_schema(source[0]),compression="zstd") as writer:
                for path in source:
                    with pq.ParquetFile(path) as pf:
                        for batch in pf.iter_batches(batch_size=60000,use_threads=False):
                            writer.write_batch(batch)
            print("Combined",stream,flush=True)



def report():
    """Derive the text tables from the same stored rows used in the illustrated atlas."""
    def tab(name):
        return pd.read_csv(OUT/(name+".csv"))
    def eq(name):
        return tab(name).query("weighting=='run'")
    names={"rate":"在线固定时长","finite":"在线有限请求","offline":"离线推理"}
    scales=["native","1s","5s","10s","30s","60s"]
    order={"native":"原始","1s":"1 s","5s":"5 s","10s":"10 s","30s":"30 s","60s":"60 s"}
    main=eq("scale_summary_all").query("stream=='cpu'")
    assoc=eq("association_summary")
    lag=eq("lag_summary")
    matched=eq("scale_summary_matched").query("is_primary & stream=='cpu'").set_index(["family","scale"])
    cov=tab("scale_coverage")
    cases=tab("representative_case_registry")
    energy=tab("energy_consistency")
    emax=energy[["abs_error_all_J","abs_error_used_J"]].max().max()
    n_cases=cases.case_id.nunique()
    n_windows=tab("window_index").window_id.nunique()
    m=pd.read_parquet(OUT/"temporal_metrics.parquet").query("is_primary & stream=='cpu'")
    w=windows()
    m=m.merge(w[["window_id","scan_group_id","demand","dataset"]],on="window_id",validate="many_to_one")
    one=m[m.scale.eq("1s")&m.status.eq("distribution")]
    def at(t,f,x):
        return t[t.is_primary&t.scale.eq(x)&t.family.eq(f)].iloc[0]
    def ratio(field):
        return f"{100*field:.3f}%"
    def fmt(v,d=3):
        return f"{v:.{d}f}" if np.isfinite(v) else "—"
    def row(*args):
        return "|"+"|".join(map(str,args))+"|\n"
    def header(*args):
        return row(*args)+row(*(["---"]*len(args)))
    def med(x):
        return quantiles(x,np.ones(len(x)),[50])[0]
    def vals(fld,fmtstr,table=main,scale="1s"):
        return "、".join(format(at(table,f,scale)[fld],fmtstr) for f in names)
    table=header("运行模式","尺度","运行数","有效箱","标准差 W","CV","P95−P5 W","绝对爬坡 P95 W/s","均值 MAE W","绝对偏差 P95 W")
    pairs=header("模式","尺度","配对运行","可估相关","Pearson","Spearman","斜率 W/W","每 100 W 对应 W","δ 均值","δ 的 P95")
    support=header("模式","尺度","运行数","原始 CV","同时间原始 CV","目标 CV","逐运行 CV 差值中位数（百分点）")
    phases=header("模式","1 s 分析区间","运行或事件数","CV","均值 MAE W","相关可估次数","Pearson","δ 均值")
    offsets=header("模式","尺度","运行数","同步 r","搜索最大 r","r 增量","峰值 τ P10/P50/P90（s）","峰值重叠 s")
    quality=header("模式","1 s 分箱覆盖 ≥90%","≥95%","100%","其中按部分覆盖计","原始缺测 s")
    for f,name in names.items():
        y=cov[cov.is_primary&cov.family.eq(f)&cov.scale.eq("1s")&cov.stream.eq("cpu")]
        quality+=row(name,*[int(y[k].sum()) for k in ["n_at_90","n_at_95","n_at_100","n_conditional_bins"]],fmt(y.lost_s.sum()))
        for field,label in [("entire_observed","外层"),("primary","主窗"),("interior_80pct","内段 80%"),("startup","启动等待")]:
            subset=lambda t:t[t.family.eq(f)&t.scale.eq("1s")&(t.is_primary if field=="primary" else t.window_type.eq(field))]
            if not len(subset(main)): continue
            a,b=subset(main).iloc[0],subset(assoc).iloc[0]
            phases+=row(name,label,a.n_runs,ratio(a.cv_p50),fmt(a.oracle_mean_mae_W_p50),b.n_identified,fmt(b.pearson_p50),ratio(b.delta_mean_p50))
        for x in scales:
            a=at(main,f,x)
            cells=[fmt(a.std_W_p50),ratio(a.cv_p50),fmt(a.p95_p5_W_p50),fmt(a.abs_p95_Wps_p50),fmt(a.oracle_mean_mae_W_p50),fmt(a.oracle_mean_p95_abs_W_p50)]
            table+=row(name,order[x],a.n_runs,a.n_bins,*(cells if a.n_runs else ["—"]*6))
            if x=="native" or not a.n_runs: continue
            c=matched.loc[(f,x)]
            support+=row(name,order[x],c.n_runs,ratio(at(main,f,"native").cv_p50),ratio(c.native_cv_p50),ratio(c.target_cv_p50),fmt(100*c.change_cv_p50))
            b=at(assoc,f,x)
            pairs+=row(name,order[x],b.n_runs,b.n_identified,fmt(b.pearson_p50),fmt(b.spearman_p50),fmt(b.slope_W_per_W_p50,5),
                       fmt(b.per100_W_p50),ratio(b.delta_mean_p50),ratio(b.delta_p95_p50))
            if x in ("1s","5s"):
                u=at(lag,f,x)
                offsets+=row(name,order[x],u.n_runs,fmt(u.r_zero_p50),fmt(u.r_peak_p50),fmt(u.r_diff_p50),
                             " / ".join(fmt(u["lag_s_"+p],0) for p in ["p10","p50","p90"]),fmt(u.peak_s_p50,0))
    fails=one[one.oracle_mean_mae_W>5]
    save_csv(fails,"shape_failures_over_5W.csv")
    domain=[]
    for f,name in names.items():
        for group,g in one[one.family.eq(f)].groupby("scan_group_id"):
            bands=[("1–25",g.demand.le(25)),("76–100",g.demand.gt(75))] if f=="rate" else [
                (str(int(level)),g.demand.eq(level)) for level in [g.demand.min(),g.demand.max()]]
            for value,k in bands:
                z=g[k]
                domain.append(dict(family=f,scan_group_id=group,planned_band=value,
                    unit="req/s" if f!="offline" else "batch",scale="1s",n_runs=len(z),n_sessions=z.session_id.nunique(),
                    cv_p50=med(z.cv),mae_W_p50=med(z.oracle_mean_mae_W),range_W_p50=med(z.range_W),n_over_5_W=(z.oracle_mean_mae_W>5).sum()))
    band=pd.DataFrame(domain)
    save_csv(band,"demand_endpoints_exploratory.csv")
    demand=header("模式和配置组","计划值","组数","次数","1 s CV","均值 MAE W","极差 W")
    for f in names:
        g=band[band.family==f]
        for level,x in g.groupby("planned_band",sort=False):
            for name,z in (x.groupby("scan_group_id") if f=="rate" else [(names[f],x)]):
                demand+=row(name,level+" "+z.unit.iloc[0],len(z),z.n_runs.sum(),ratio(med(z.cv_p50)),fmt(med(z.mae_W_p50)),fmt(med(z.range_W_p50)))
    threshold=header("模式","运行数","CV ≤1%","MAE ≤5 W","MAE/均值 ≤1%","δ 均值 ≤1%","最大 MAE W")
    fractions=eq("shape_thresholds").query("is_primary & scale=='1s'")
    for f,name in names.items():
        y=one[one.family.eq(f)]
        z=fractions[fractions.family.eq(f)]
        def passed(k,t):
            v=z[(z.metric==k)&(z.threshold==t)].iloc[0]
            return f"{v.n_pass}/{v.n_runs}"
        threshold+=row(name,len(y),passed("cv",.01),passed("oracle_mean_mae_W",5.),passed("oracle_mean_mae_relative",.01),
                       passed("delta_mean",.01),fmt(y.oracle_mean_mae_W.max()))
    cvals=cases[cases.rule.eq("high_cv")].merge(one[["window_id","cv","range_W","oracle_mean_mae_W","abs_max_Wps"]],on="window_id")
    extreme=header("事后最高原始 CV","需求配置","1 s CV","极差 W","MAE W","最大绝对爬坡 W/s")
    for x in cvals.itertuples():
        extreme+=row(f"[{x.run_id}](../figures/temporal/{x.case_id}_trace.png)",f"{x.demand:g} "+("batch" if x.family=="offline" else "req/s"),
                     ratio(x.cv),fmt(x.range_W),fmt(x.oracle_mean_mae_W),fmt(x.abs_max_Wps))
    outer=main.query("window_type=='entire_observed' & family=='rate' & scale=='60s'").iloc[0]
    start=main.query("window_type=='startup' & family=='rate' & scale=='60s'").iloc[0]
    text=f"""# 任务 D　执行期间和启动期间，CPU 代理功率有多稳定

**执行主窗的秒级形态通常可先用本窗常量描述，启动等待期和少数突变运行需要单独处理。** 对在线固定时长、在线有限请求、离线推理三类主窗，1 s 分箱下单次运行 CV 的中位数依次为 {vals('cv_p50','.3%')}。如果事先已知本窗实际均值，用该值描述整段曲线的 MAE 中位数依次为 {vals('oracle_mean_mae_W_p50','.3f')} W。已知均值这个条件至关重要。任务 E 才评价在看不到当前实测均值时能达到的误差。

NLR Kestrel 三种运行各对应一个采集会话和一台不同的主机。任务 A 的 P 分支只授权 **RAPL 顶层 0+1 代理**，两条 core 子通道单列查看，物理插槽映射、全 CPU 域身份和分项计量精度仍未核实。下文 GPU 为同作业可见的四卡 NVML 合计。所有功率及比值限于这些测量边界。

[实测图册与运行索引](../figures/temporal/README.md) · [指标定义与复算入口](../04_temporal_analysis/metric_dictionary.md) · [冻结分析协议](../00_protocol/temporal_protocol.json)

## 1　窗口、时间支持和能量

主窗逐次计数，固定时长采用外层起点后 60 至 240 s 的协议候选段，未逐请求确认实际到达或饱和。有限请求采用 vLLM 结果记录时间回推执行时长，受时间戳精度与结束写入延迟影响，两个无记录的运行只进入外层对照。离线采用执行事件边界，外层与主窗相同。中间 80% 是敏感性裁剪。启动等待从独立服务事件取到就绪，不拆分加载、空闲等未知子状态。主窗、外层与内段相互重叠，共 {n_windows:,} 个分析窗口，不能相加为独立样本。

每一窗口单独归零。CPU 能量差分对应实际区间均值，NVML 在任务 A 授权的有效区间作前向保持。两者轮询间隔约 0.1 s，不能据此推定相同物理响应速度。各域保留实际覆盖，配对采用时间交集。空洞不插值，尾箱不补齐。按有效秒对功率积分，只有足宽且覆盖至少 95% 的箱可用，未完全覆盖时除以实测秒数。下表列出主窗覆盖敏感性，原始缺测只计算一次。

{quality}
[能量守恒表](../04_temporal_analysis/energy_consistency.csv) 分域检查全部可观测时间，以及合规箱覆盖的时间。原始区间积分和分箱积分共 {len(energy):,} 个通道对照行，两种检验的最大绝对差为 {emax:.3g} J，均在 10⁻⁶ J 加原积分绝对值的 10⁻⁸ 倍以内。该检验只排查重采样错误，不能校准传感器。

## 2　尺度、波动与常量近似

每次运行先按有效秒统计，以下为运行等权中位数。每个模式仅一个会话，会话等权与运行等权结果相同。每次至少有 5 个合规分箱才报告分布。表中的箱数只统计达到此条件的运行。P95 先在各窗内求取，再跨运行取中位数，不能作为瞬时上限。

{table}
![主窗多尺度的运行内波动与误差](../figures/temporal/D_scale_distribution.png)

原始区间的绝对爬坡 P95 与 1 s 的结果相差明显。分母是相邻实际中心时刻之差，只用连续全覆盖箱，阶段边界不跨越。[正负方向及绝对爬坡](../04_temporal_analysis/ramp_metrics.csv) 和 [爬坡图](../figures/temporal/D_ramps.png) 单列功率跳变 W 与速率 W/s。固定时长每次 180 s 最多有三个分钟箱，因此只能报告均值和探索性端点。另两类主窗也无足够的分钟箱。外层固定时长有 {outer.n_runs} 次达到分钟分布门槛，CV 中位数 {ratio(outer.cv_p50)}，含预热或尾段。一次固定时长服务启动等待的分钟 CV 为 {ratio(start.cv_p50)}。两者均无法补足活跃期分钟证据。

### 区分平滑和运行构成

下表首列原始 CV 使用该模式所有主窗。之后两列在目标尺度每次获准的完全相同的运行和有效秒上，分别计算原始及目标 CV。最后一列先对每次求差再作汇总。

{support}
有限请求能够形成五个 10 s 箱的长运行原本就较平稳。离线长运行的原始 CV 反而较高。两类在固定时间支持后仍有平滑效果，因而不能把所有尺度间差异都归因于分箱。见 [同支持对照图](../figures/temporal/D_matched.png)。

## 3　阶段、需求和失效条件

{phases}
对有限请求，内段比外层平稳，去除边缘也会改变可识别相关的样本。两次服务启动等待分别有 1 s MAE {at_start(main,'rate'):.2f} W 和 {at_start(main,'finite'):.2f} W，建议以可观测的启动、就绪、执行事件为起点研究分段功率。两例各只发生一次，无从估计启动的跨会话方差。没有独立空闲、已加载空闲或 CPU 压测时间序列，不能把低功率段补标成这些状态。

下表为事后探索，固定时长对每个数据集比较低、高两个配置区间。有限请求和离线先在各扫描组最低及最高配置内按运行取中位数，再对组等权取中位数。有限请求用配置请求率，离线用批量。运行顺序、输出限制、重复执行与采集时间可能混杂，不能解释为外部真实到达率引起的效应。

{demand}
一般而言高配置端的 1 s 绝对偏差较高，但配置区间不能识别全部异常。以主窗实际均值作为常量时，以下敏感性计数用于展示容差依赖。相对 MAE 分母只取本窗 CPU 代理均值，δ 的分母为同一时刻代理与 GPU 合计。

{threshold}
1 s MAE 超过 5 W 的主窗共 {len(fails)} 次，详见 [失效清单](../04_temporal_analysis/shape_failures_over_5W.csv)。小的两项合计误差可以与局部尖峰并存。[阈值全表](../04_temporal_analysis/shape_thresholds.csv) 另列多档绝对、相对和 CV 容差。上述范围均不能充当外部验收标准。

{extreme}
原始最大绝对爬坡出现于 [offline_000739](../figures/temporal/D23_trace.png)。相对执行起点约 34 s，连续区间中存在约 0.269 s 和 0.022 s 的异常长短组合，邻点回升约 165 W，折合约 2699 W/s。保留该点并标记对间隔敏感，不据此认定硬件出现同幅瞬态。固定时长 [rate_000012](../figures/temporal/D24_scales.png) 即使在低配置也出现明显脉冲。原始最高 CV、最低 CV、最大爬坡、最大极差都按预登记规则事后选取，不能用于估计发生频率。

## 4　GPU 能解释多少执行过程中的波动

有效共同分析分辨率从 1 s 起，NVML 轮询可能反复取得约 1 s 内部平滑读数。每窗先按共同覆盖秒数中心化和加权，计算 Pearson、加权秩 Spearman 及带截距回归的斜率。任一通道极差低于 1 W 与绝对中位数 1% 二者中的较大值时，仅保留实测极差和形态偏差。下表每列均在各自有效运行集合上取中位数，δ 使用本次配对均值作常量。

{pairs}
1 s 同步相关的方向和幅度不一致，典型每 100 W GPU 变化对应的代理变化不足 1 W。有限请求和离线在 10 s 看似相关较强，但分别只有 {at(assoc,'finite','10s').n_identified} 和 {at(assoc,'offline','10s').n_identified} 次可估。外层段的共同起停、截取内段、近常量筛选均会改变结果。缺少跨会话验证，当前证据不足以用 GPU 单独重建 CPU 代理的动态变化。见 [同步关联与形态误差](../figures/temporal/D_synchronous.png)。

### 有界偏移敏感性

在同主机同会话可对齐的主窗内探索 corr(C(t), G(t+τ))，τ 为正表示先读到 CPU 变化。只在连续全覆盖区段内考察 ±5 s，步长为 1 或 5 s，每个偏移至少 30 对且不少于零偏移全覆盖箱数的 80%。表内先逐次搜索最大有符号相关，再对零偏移和峰值均可估的运行取中位数。与上一表零偏移的支持条件不同。峰值列带有搜索偏差。

{offsets}
两类短运行无法支持 5 s 的偏移分析。各模式峰值位置跨正负偏移，设备响应、采样误差和窗口时间戳精度均可能影响曲线。[完整偏移诊断](../figures/temporal/D_lags.png) 不产生对齐修正，不用于推断方向、因果或真实延迟。没有独立会话重复与经校验的独立时钟，未按时间点构造置信区间或检验。

## 5　下一步和复算范围

对仅关心典型执行过程平均负荷的秒级应用，保留分模式常量作形态基线，另评估均值预测误差。若应用对秒内尖峰、短时爬坡或启动功率敏感，优先核实传感器瞬态响应和异常间隔，并用事件标注建立启动与突变样本，重复测量高配置端及上述失效组合。固定时长有 30 s 描述依据，另外两类在 10 s 已有显著支持收缩。分钟研究需要更长、状态明确且有独立主机或会话重复的实测记录。

[案例登记表](../04_temporal_analysis/representative_case_registry.csv) 对应 {n_cases} 个独立图例，包含固定时长两组低中高配置、有限请求及离线的重复条件、两次启动与事后诊断。图册原始线保留有效间隔，局部放大固定在窗口中段 10 s，会话总览才使用最小最大包络。原始域及 GPU 图共用同一会话时间轴，各自以本窗口实测均值为分母。所有分箱均从真实有效日志重新积分。
"""
    (ROOT/"reports").mkdir(exist_ok=True)
    (ROOT/"reports/task_D_temporal_multiscale.md").write_text(text,encoding="utf8")
    print("D report written",len(text),flush=True)


def at_start(main,f):
    return main[main.family.eq(f)&main.scale.eq("1s")&main.window_type.eq("startup")].oracle_mean_mae_W_p50.iloc[0]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage",choices=["calculate","summaries","report","all"],nargs="?",default="all")
    cli.add_argument("--jobs",type=int,choices=[1,2,3,4],default=2)
    a=cli.parse_args()
    w=windows()
    if a.stage in ("calculate","all"):
        by_session(w,a.jobs)
    if a.stage in ("summaries","all"):
        summary_tables()
        representative_cases(w)
    if a.stage in ("report","all"):
        report()


if __name__=="__main__":
    main()
