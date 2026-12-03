# -*- coding: utf-8 -*-
"""H136 (registered 3 Dec 2026, 16:29 UTC, before this file): a join bar for gold and silver fitted to the metals' own
opening Lead, so the VIP members get more metal setups than the 5.0 bar allows. Reads H130's per-setup files; research
only; changes nothing.

    python research/h136_metals_bar.py --out research/out/h136_metals_bar
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research"))
import h126_bounce_add as h126  # noqa: E402

H130 = os.path.join(ROOT, "research", "out", "h130_metals_members")
METALS = ("XAUUSD", "XAGUSD")
START, MID, HOLD, END = (pd.Timestamp(d, tz="UTC").value // 10 ** 6
                         for d in ("2020-02-21", "2023-06-08", "2025-11-11", "2026-12-01"))
BAR_GRID = tuple(x / 2 for x in range(0, 11))
Q_GRID = (50, 60, 70, 80, 90)
COSTS = {"eng": None, "c05": 0.0005, "c10": 0.0010}
Y = 365.25 * 86400e3


def load(sym):
    t = pd.read_csv(os.path.join(H130, "trades_trail_%s.csv" % sym))
    t["coin"] = sym
    risk = (t.p_in - t.stop0).abs()
    for k, c in COSTS.items():
        cost = t.cost_side if c is None else c
        t["r_" + k] = (t.side * (t.p_out - t.p_in) - cost * (t.p_in + t.p_out)) / risk
    # C's bar: the q-th percentile of this metal's opening Leads over the previous 365 days of setups (past only)
    s = pd.Series(t.lead_dir.values, index=pd.to_datetime(t.t_in_ms, unit="ms", utc=True))
    first = s.index[0] + pd.Timedelta(days=365)
    for q in Q_GRID:
        v = s.rolling("365D", closed="left").quantile(q / 100.0).to_numpy(copy=True)
        v[s.index < first] = np.nan
        t["pct%d" % q] = v
    return t


def summ(x, lo=None, hi=None):
    if lo is not None:
        x = x[x.t_in_ms >= lo]
    if hi is not None:
        x = x[x.t_in_ms < hi]
    yrs = ((hi or END) - (lo or START)) / Y
    out = {"n": int(len(x)), "per_year": float(len(x) / yrs)}
    for k in COSTS:
        out["r_" + k] = float(x["r_" + k].sum())
    out["won_pct"] = float((x.r_c05 > 0).mean() * 100) if len(x) else None
    return out


def report(x):
    r = {"whole": summ(x), "h1": summ(x, hi=MID), "h2": summ(x, lo=MID), "holdout": summ(x, lo=HOLD),
         "worst_fall_r_c05": h126.fall_r(x.t_out_ms.values, x.r_c05.values) if len(x) else 0.0}
    for sym in METALS:
        y = x[x.coin == sym]
        r[sym] = {"h1": summ(y, hi=MID), "h2": summ(y, lo=MID)}
    yr = pd.to_datetime(x.t_in_ms, unit="ms", utc=True).dt.year
    r["by_year"] = {int(k): int(v) for k, v in yr.value_counts().sort_index().items()}
    return r


def pick(t, key, grid, mask_fn):
    """The grid value with the most first-half R at 0.05% (ties: the stricter, fewer trades)."""
    h1 = t[t.t_in_ms < MID]
    return max(grid, key=lambda g: (round(float(h1[mask_fn(h1, g)].r_c05.sum()), 9), g))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    data = {s: load(s) for s in METALS}
    res = {"candidates": {}, "picks": {}}
    for side_name, side_sel in (("both", lambda t: t), ("longs", lambda t: t[t.side == 1])):
        T = {s: side_sel(d) for s, d in data.items()}
        cand = {}
        cand["A_bar5"] = pd.concat([t[t.lead_dir >= 5.0] for t in T.values()])
        bars = {s: pick(t, "bar", BAR_GRID, lambda d, g: d.lead_dir >= g) for s, t in T.items()}
        cand["B_fixed_bar_walk"] = pd.concat([t[t.lead_dir >= bars[s]] for s, t in T.items()])
        qs = {s: pick(t, "q", Q_GRID, lambda d, g: d.lead_dir >= d["pct%d" % g]) for s, t in T.items()}
        cand["C_own_size_walk"] = pd.concat([t[t.lead_dir >= t["pct%d" % qs[s]]] for s, t in T.items()])
        cand["every_setup"] = pd.concat(T.values())
        res["picks"][side_name] = {"B_bar": bars, "C_q": qs}
        for k, x in cand.items():
            res["candidates"]["%s/%s" % (side_name, k)] = report(x)
    holds = {}
    for k, v in res["candidates"].items():
        if k.endswith("every_setup"):
            continue
        ok = v["h2"]["r_c05"] > 0 and v["h2"]["r_c10"] > 0
        if k.endswith("A_bar5"):
            ok = ok and v["h1"]["r_c05"] > 0
        holds[k] = bool(ok)
    res["holds"] = holds
    verdict = {}
    for side_name in ("both", "longs"):
        ok = [k for k in holds if holds[k] and k.startswith(side_name + "/")]
        best = max(ok, key=lambda k: (res["candidates"][k]["h2"]["per_year"], res["candidates"][k]["h2"]["r_c05"])) \
            if ok else None
        base = res["candidates"]["%s/A_bar5" % side_name]["h2"]["per_year"]
        verdict[side_name] = {"best": best or "no fuller bar shown to hold",
                              "lifts_frequency": bool(best and res["candidates"][best]["h2"]["per_year"] >= 2 * base)}
    res["verdict"] = verdict
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    print("picks", json.dumps(res["picks"]))
    for k, v in res["candidates"].items():
        print("%-26s %-5s | whole %4d (%.0f/yr) eng %+.1fR .05 %+.1fR .10 %+.1fR | h1 %+.1f/%+.1f | h2 %3d (%.0f/yr) "
              "eng %+.1f .05 %+.1f .10 %+.1f | hold %d %+.1f | fall %.1f | gold h2 %+.1f silver h2 %+.1f | %s" % (
                  k, holds.get(k, "-"), v["whole"]["n"], v["whole"]["per_year"], v["whole"]["r_eng"],
                  v["whole"]["r_c05"], v["whole"]["r_c10"], v["h1"]["r_c05"], v["h1"]["r_c10"], v["h2"]["n"],
                  v["h2"]["per_year"], v["h2"]["r_eng"], v["h2"]["r_c05"], v["h2"]["r_c10"], v["holdout"]["n"],
                  v["holdout"]["r_c05"], v["worst_fall_r_c05"], v["XAUUSD"]["h2"]["r_c05"],
                  v["XAGUSD"]["h2"]["r_c05"], {y: n for y, n in v["by_year"].items() if y >= 2024}))
    print("VERDICT", json.dumps(verdict))


if __name__ == "__main__":
    main()
