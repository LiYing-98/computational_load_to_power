"""D. Build test vectors from the original reference rows and development domain.

Only for acceptance. No fitted object, archived prediction, response or target
is read. Diagnostic keys, paper identifiers and proof never enter the vectors.
"""
from math import inf, nextafter
from pathlib import Path

import pandas as pd


DATA = Path(__file__).resolve().parents[1] / "01_data"
C = "x_deployment_max_num_seqs"
GPU = "x_hardware_gpu_model"
N = "x_hardware_num_gpus"
RHO = "rho_request"


def build(level: str, cols: list[str]) -> tuple[dict, dict]:
    """Return named inputs and evidence of the conditions they exercise."""
    refs = pd.read_parquet(DATA / "reference_features.parquet",
                           columns=["paper_row_id", "eligible_B5", *cols])
    refs = refs.set_index("paper_row_id")
    if not refs.index.is_unique:
        raise ValueError("duplicate reference id")
    pair = pd.read_parquet(DATA / "pair_master.parquet", columns=[
        "split", "is_reference_anchor", "ref_paper_row_id", RHO])
    dev = pair[pair.split.eq("development") & ~pair.is_reference_anchor].join(
        refs, on="ref_paper_row_id", validate="many_to_one")
    if level == "B5":
        dev = dev[dev.eligible_B5]
    if len(dev) != (1225 if level == "B5" else 1712):
        raise ValueError("Incorrect development domain size")
    keys = [field for field in (C, GPU, N) if field in cols]
    proof = dict(development_pairs=len(dev), local_key_fields=keys, origins={},
                 sparse_rule="inside range and nearest absolute distance > 0.05")
    cases = {}

    def add(name, rho, source="P0010", changes=None):
        if name in cases or not 0 <= rho <= 1:
            raise ValueError(f"Invalid probe {name} at {rho!r}")
        if level == "B5" and not refs.at[source, "eligible_B5"]:
            raise ValueError(f"Unexpected unqualified B5 source {source}")
        values = refs.loc[source, cols].to_dict()
        values = {c: None if pd.isna(x) else x for c, x in values.items()}
        if changes:
            if not changes.keys() <= values.keys():
                raise ValueError(f"Non-model fields for {level} in {name}")
            values.update(changes)
        cases[name] = dict(rho_request=float(rho), reference_pre_features=values)
        proof["origins"][name] = dict(reference=source if cols else None,
                                      changed_fields=list(changes or {}))

    def sides(prefix, rho, source="P0010"):
        add(prefix + "_below", nextafter(rho, -inf), source)
        add(prefix, rho, source)
        add(prefix + "_above", nextafter(rho, inf), source)

    for name, value in [("example_0", 0), ("example_473", .473),
                        ("example_99", .99), ("example_1", 1),
                        ("after_zero", nextafter(0., 1.)),
                        ("before_one", nextafter(1., 0.)),
                        ("very_low", .00010203), ("near_one", .999912345),
                        ("non_grid", .4732198765432109)]:
        add(name, value)
    if level == "B1":
        for percent in (10, 25, 50, 75, 90):
            sides(f"knot_{percent}", percent / 100)

    def domain(prefix, rows, source):
        x = sorted(set(rows[RHO]))
        sides(prefix + "_min", x[0], source)
        sides(prefix + "_max", x[-1], source)
        proof[prefix] = dict(n_distinct=len(x), minimum=x[0], maximum=x[-1],
                             largest_interval=max(b - a for a, b in zip(x, x[1:])),
                             reference_key=[refs.at[source, k].item()
                                            if hasattr(refs.at[source, k], "item")
                                            else refs.at[source, k] for k in keys])

    domain("global", dev, "P0010")
    if not keys:
        if proof["global"]["largest_interval"] > .10:
            raise ValueError("Unexamined sparse global interval")
        proof["gap"] = "No global interior gap with nearest distance > 0.05"
        return cases, proof

    groups = dev.groupby(keys, dropna=False)
    selected = tuple(refs.at["P0010", k] for k in keys)
    # Find actual neighbouring observations, never a rounded plotting grid.
    intervals = []
    for key, rows in groups:
        if key == selected:
            domain("local", rows, "P0010")
        ordered = sorted(set(rows[RHO]))
        source = rows.ref_paper_row_id.iloc[0]
        intervals.extend((b - a, a, b, source, key) for a, b in zip(ordered, ordered[1:]))
    if "local" not in proof:
        raise ValueError("Expected a P0010 local domain")
    _, left, right, source, key = max(intervals)
    mid = (left + right) / 2
    if min(mid - left, right - mid) <= .05:
        raise ValueError("Expected a confirmed sparse neighbourhood")
    add("gap_midpoint", mid, source)
    sides("gap_left_plus_05", left + .05, source)
    sides("gap_right_minus_05", right - .05, source)
    proof["gap"] = dict(local_key=list(key), observed_left=left, observed_right=right,
                        nearest_distance={name: min(q[RHO] - left, right - q[RHO])
                                          for name, q in cases.items() if name.startswith("gap_")})

    caps = sorted(set(dev[C]))
    high = 8192
    if not (refs.at["P0005", C] == 8 < min(caps) <= max(caps) < high):
        raise ValueError("Test caps are no longer outside the training envelope")
    proof["cap"] = dict(development_values=caps, below=8, above=high)
    add("unseen_low_cap_P0005", .473, "P0005")
    above = {C: high}
    if level in ("B4", "B5"):
        above["x_p5_max_num_seqs_per_gpu"] = high / refs.at["P0010", N]
    add("unseen_high_cap", .473, changes=above)
    if level == "B2":
        return cases, proof

    combo = tuple(refs.at["P0128", k] for k in keys)
    if combo in groups.groups or not all(x in set(dev[k]) for k, x in zip(keys, combo)):
        raise ValueError("P0128 must be an unseen combination of known marginals")
    proof["unseen_joint"] = dict(key=[int(combo[0]), combo[1], int(combo[2])],
                                matching_pairs=0, marginal_counts=[
                                    int(dev[k].eq(x).sum()) for k, x in zip(keys, combo)])
    add("unseen_joint_P0128", 1, "P0128")
    add("high_response_P0506", 1, "P0506")

    # Synthetic device name only: same published specifications as the source.
    unseen = "ExampleGPU-X"
    allowed = sorted(set(dev[GPU]))
    if unseen in allowed:
        raise ValueError("Unexpected known category")
    proof["gpu_category"] = dict(development_values=allowed, new=unseen)
    add("unseen_gpu", .473, changes={GPU: unseen})

    # Replicate the single-GPU P0005 unit 16 times, with 8 sequences per GPU.
    # Number of model-parallel devices per replica, weight ratios etc. stay fixed.
    count = 16
    if count <= dev[N].max() or refs.at["P0005", N] != 1 or 8 * count not in caps:
        raise ValueError("Unexpected replica probe prerequisites")
    replica = {C: 8 * count, N: count}
    if level in ("B4", "B5"):
        replica["x_deployment_data_parallel"] = count
        replica["x_hardware_aggregate_rated_power_w"] = count * refs.at[
            "P0005", "x_hardware_rated_power_w"]
    proof["gpu_count"] = dict(development_values=sorted(set(dev[N])), new=count)
    add("more_replicas", .473, "P0005", replica)

    if level in ("B4", "B5"):
        peak = "x_hardware_precision_matched_peak_compute_tflops"
        if not pd.isna(refs.at["P0151", peak]):
            raise ValueError("Missing peak-compute case changed")
        proof["nullable_field"] = peak
        add("missing_peak_P0151", .473, "P0151")
    if level == "B5":
        proof["structural_zeros"] = {}
        for row in ("P0085", "P0509"):
            fields = ["x_p5_gqa_ratio_applicable", "x_p5_gqa_ratio"]
            if row == "P0509":
                fields.extend(["x_p5_transformer_composition_applicable",
                               "x_p5_dense_layer_fraction", "x_p5_moe_layer_fraction"])
            if not all(refs.at[row, c] == 0 for c in fields):
                raise ValueError(f"Structural zero fixture changed for {row}")
            proof["structural_zeros"][row] = fields
            add("structural_zero_" + row, .473, row)
    return cases, proof
