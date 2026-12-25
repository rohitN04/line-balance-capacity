"""Time study, waste identification, line balancing and capacity plan for a
manual electronics final-assembly cell.

DATA: SIMULATED. 30 stopwatch cycles per work element for a protective-relay
style final assembly cell (8 value-add elements + 3 observed waste elements),
with operator performance ratings. Nothing here is SEL data.

Methods (standard industrial engineering):
  * Standard time = mean observed time x performance rating x (1 + PF&D allowance 12%)
  * Time study sample size check: n' = (40 * sqrt(n*sum(x^2) - sum(x)^2) / sum(x))^2  (+/-5%, 95%)
  * Takt time = available production seconds / weekly demand
  * Line balancing: Ranked Positional Weight (Helgeson-Birnie) with precedence constraints
  * Balance efficiency = total work content / (stations x bottleneck time)
  * Capacity scenarios at +20% and +40% demand
"""
import json
import math
import os

import numpy as np
import pandas as pd

ELEMENTS = {  # name: (mean seconds, CV, predecessors, value_add)
    "A Kit parts":                 (44, 0.08, [], True),
    "B Mount main board":          (68, 0.07, ["A Kit parts"], True),
    "C Hand-solder terminal block": (92, 0.19, ["B Mount main board"], True),
    "D Install front panel":       (58, 0.08, ["B Mount main board"], True),
    "E Conformal coat touch-up":   (38, 0.12, ["C Hand-solder terminal block"], True),
    "F Fasten cover and label":    (49, 0.09, ["D Install front panel", "E Conformal coat touch-up"], True),
    "G Functional test":           (112, 0.06, ["F Fasten cover and label"], True),
    "H Inspect and pack":          (52, 0.08, ["G Functional test"], True),
}
WASTE = {  # observed non-value-add per unit, and the Lean waste type
    "Walk to parts rack (motion)":   (21, 0.20, "C Hand-solder terminal block"),
    "Search for driver bits (motion)": (11, 0.35, "F Fasten cover and label"),
    "Wait for test fixture (waiting)": (33, 0.40, "G Functional test"),
}
AS_IS = [  # current station assignment (one operator each)
    ["A Kit parts", "B Mount main board"],
    ["C Hand-solder terminal block"],
    ["D Install front panel"],
    ["E Conformal coat touch-up", "F Fasten cover and label"],
    ["G Functional test"],
    ["H Inspect and pack"],
]
PFD = 0.12
CYCLES = 30
DEMAND = 1600                     # units per week
AVAILABLE_S = 2 * 5 * 7.0 * 3600  # 2 shifts x 5 days x 7.0 productive hours


def time_study(seed=4):
    rng = np.random.default_rng(seed)
    rows = []
    for name, spec in {**{k: (v[0], v[1]) for k, v in ELEMENTS.items()}, **{k: (v[0], v[1]) for k, v in WASTE.items()}}.items():
        mu, cv = spec
        sigma = math.sqrt(math.log(1 + cv * cv))
        obs = rng.lognormal(math.log(mu) - sigma * sigma / 2, sigma, CYCLES)
        rating = 1.0 if name in WASTE else float(rng.choice([0.95, 1.0, 1.05, 1.10]))  # waste is not rated
        for i, t in enumerate(obs, 1):
            rows.append({"element": name, "cycle": i, "observed_s": round(float(t), 2), "rating": rating,
                         "type": "Waste" if name in WASTE else "Value-add"})
    return pd.DataFrame(rows)


def standards(obs):
    g = obs.groupby("element")
    out = pd.DataFrame({"mean_s": g.observed_s.mean(), "sd_s": g.observed_s.std(), "rating": g.rating.first(),
                        "type": g.type.first(), "n": g.observed_s.count()})
    out["normal_s"] = out.mean_s * out.rating
    out["standard_s"] = out.normal_s * (1 + PFD)
    sx = g.observed_s.sum(); sx2 = g.observed_s.apply(lambda s: (s ** 2).sum())
    out["n_required"] = np.ceil((40 * np.sqrt(out.n * sx2 - sx ** 2) / sx) ** 2).astype(int)
    out["enough_cycles"] = out.n >= out.n_required
    return out


def station_load(assign, std):
    return [sum(std.loc[e, "standard_s"] for e in st) for st in assign]


def rpw_balance(std, takt):
    names = list(ELEMENTS)
    succ = {n: [m for m in names if n in ELEMENTS[m][2]] for n in names}

    def all_succ(n):
        s = set()
        for m in succ[n]:
            s |= {m} | all_succ(m)
        return s
    rpw = {n: std.loc[n, "standard_s"] + sum(std.loc[m, "standard_s"] for m in all_succ(n)) for n in names}
    order = sorted(names, key=lambda n: -rpw[n])
    stations, done = [], set()
    while len(done) < len(names):
        st, load = [], 0.0
        for n in order:
            if n in done or not set(ELEMENTS[n][2]) <= done | set(st):
                continue
            t = std.loc[n, "standard_s"]
            if load + t <= takt:
                st.append(n); load += t
        if not st:
            raise ValueError("element longer than takt")
        stations.append(st); done |= set(st)
    return stations


def metrics(assign, std, takt):
    loads = station_load(assign, std)
    work = sum(loads)
    bottleneck = max(loads)
    return {"stations": len(assign), "loads_s": [round(l, 1) for l in loads], "bottleneck_s": round(bottleneck, 1),
            "balance_efficiency": work / (len(assign) * bottleneck), "labor_utilization": work / (len(assign) * takt),
            "max_weekly_output": int(AVAILABLE_S // bottleneck), "meets_takt": bottleneck <= takt}


def run(seed=4):
    obs = time_study(seed)
    std = standards(obs)
    va = std[std.type == "Value-add"]
    waste = std[std.type == "Waste"]
    takt = AVAILABLE_S / DEMAND
    work_va = va.standard_s.sum()

    # as-is line carries the waste inside the stations where it was observed
    std_asis = std.copy()
    for w, (_, _, host) in WASTE.items():
        std_asis.loc[host, "standard_s"] += std.loc[w, "standard_s"]
    asis = metrics(AS_IS, std_asis, takt)

    # future state: kaizen removes waste (point-of-use bins, shadow board, 2nd fixture) then RPW rebalance
    bal = rpw_balance(va, takt)
    future = metrics(bal, va, takt)
    theoretical_min = math.ceil(work_va / takt)

    scenarios = {}
    for up in (0.20, 0.40):
        t = AVAILABLE_S / (DEMAND * (1 + up))
        longest = va.standard_s.max()
        if longest > t:
            scenarios[f"+{int(up*100)}%"] = {"takt_s": round(t, 1), "feasible_single_line": False,
                                            "constraint": va.standard_s.idxmax(), "constraint_s": round(longest, 1)}
        else:
            b = rpw_balance(va, t)
            scenarios[f"+{int(up*100)}%"] = {"takt_s": round(t, 1), "feasible_single_line": True, **metrics(b, va, t)}

    res = {
        "observations": len(obs), "elements": len(ELEMENTS), "waste_elements": len(WASTE), "cycles_per_element": CYCLES,
        "takt_s": round(takt, 1), "work_content_va_s": round(work_va, 1),
        "waste_s_per_unit": round(waste.standard_s.sum(), 1),
        "waste_share_of_asis_cycle": waste.standard_s.sum() / (work_va + waste.standard_s.sum()),
        "waste_by_type": waste.standard_s.round(1).to_dict(),
        "elements_needing_more_cycles": std[~std.enough_cycles][["n", "n_required"]].to_dict("index"),
        "as_is": asis, "future": future, "future_stations": bal, "theoretical_min_stations": theoretical_min,
        "operators_freed": asis["stations"] - future["stations"],
        "scenarios": scenarios,
    }
    return res, obs, std


def export(res, obs, std, path="out/time_study_workbook.xlsx"):
    """Excel with LIVE formulas for standard time and takt; tidy CSVs for Power BI."""
    from openpyxl import Workbook
    os.makedirs("out", exist_ok=True)
    wb = Workbook()
    ws = wb.active; ws.title = "Standard times"
    ws.append(["element", "type", "mean observed (s)", "rating", "PF&D", "normal (s)", "standard (s)", "cycles", "cycles required"])
    for i, (e, r) in enumerate(std.iterrows(), start=2):
        ws.append([e, r.type, round(r.mean_s, 2), r.rating, PFD, f"=C{i}*D{i}", f"=F{i}*(1+E{i})", int(r.n), int(r.n_required)])
    n = len(std) + 1
    wt = wb.create_sheet("Takt")
    for row in [["Weekly demand", DEMAND], ["Available seconds/week", AVAILABLE_S], ["Takt (s)", "=B2/B1"],
                ["Value-add work content (s)", f"=SUMIFS('Standard times'!G2:G{n},'Standard times'!B2:B{n},\"Value-add\")"],
                ["Theoretical min stations", "=ROUNDUP(B4/B3,0)"]]:
        wt.append(row)
    wb.save(path)
    obs.to_csv("out/fact_observations.csv", index=False)
    std.reset_index().to_csv("out/dim_elements.csv", index=False)


if __name__ == "__main__":
    res, obs, std = run()
    print(json.dumps(res, indent=1, default=float))
    print(std.round(2).to_string())
    export(res, obs, std)
