# -*- coding: utf-8 -*-
"""H143 (registered 7 Dec 2026, 18:22 UTC, before this file): a drawdown brake on the VIP members' BTC/ETH longs (H135
candidate A: H133 live trail longs, opening Lead >= 5.0 BTC / 3.0 ETH). The brake reads only the full-size path's trades
closed before each entry. Research only; changes nothing.

    python research/h143_member_brake.py --out <folder>
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h126_bounce_add as h126  # noqa: E402
import h135_long_rules as h135  # noqa: E402

FALL_ON, FALL_OFF = 10.0, 5.0
VARIANTS = {"V0": None, "D1_half_fall": ("fall", 0.5), "D2_pause_fall": ("fall", 0.0),
            "L1_half_run3": ("run", 0.5, 3), "L2_pause_run4": ("run", 0.0, 4)}


def members():
    L = h135.setups("live")
    L = pd.concat([L[(L.coin == c) & (L.lead_dir >= b)] for c, b in h135.BARS.items()], ignore_index=True)
    return L.sort_values(["t_in_ms", "coin"], kind="stable").reset_index(drop=True)


def sizes(L, rule):
    """Size per trade (1, 0.5 or 0) from the full-size path's closed trades before each entry."""
    n = len(L)
    if rule is None:
        return np.ones(n)
    order = np.argsort(L.t_out_ms.values, kind="stable")
    t_out, r = L.t_out_ms.values[order], L.r_mult.values[order]
    k, cum, peak, run, on = 0, 0.0, 0.0, 0, False
    out = np.ones(n)
    for i in range(n):
        t = L.t_in_ms.values[i]
        while k < n and t_out[k] < t:                        # trades closed before this entry, in exit order
            cum += r[k]
            peak = max(peak, cum)
            run = run + 1 if r[k] <= 0 else 0
            if rule[0] == "fall":
                fall = peak - cum
                on = True if fall >= FALL_ON else (False if fall <= FALL_OFF else on)
            else:
                on = True if run >= rule[2] else (False if r[k] > 0 else on)
            k += 1
        out[i] = rule[1] if on else 1.0
    return out


def stats(L, s):
    x = L.assign(r_b=L.r_mult.values * s)
    seg = lambda m: float(x[m].r_b.sum())  # noqa: E731
    return {"sum_r": float(x.r_b.sum()), "r_per_year": float(x.r_b.sum() / h135.YEARS),
            "worst_fall_r": h126.fall_r(x.t_out_ms.values, x.r_b.values),
            "h1": seg(x.t_in_ms < h135.MID_MS), "h2": seg(x.t_in_ms >= h135.MID_MS),
            "holdout": seg(x.t_in_ms >= h135.HOLD_MS), "braked": int((s < 1).sum()), "skipped": int((s == 0).sum()),
            "trades": int(len(x)), "coins": {c: float(x[x.coin == c].r_b.sum()) for c in h135.COINS}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    L = members()
    res = {"trades": int(len(L)), "variants": {}}
    for name, rule in VARIANTS.items():
        res["variants"][name] = stats(L, sizes(L, rule))
    v0 = res["variants"]["V0"]
    verdict = {}
    for name, v in res["variants"].items():
        if name == "V0":
            continue
        if v["braked"] < 20:
            verdict[name] = "too few cases to judge"
            continue
        ok = (v["worst_fall_r"] >= 0.75 * v0["worst_fall_r"] and v["h1"] >= 0.8 * v0["h1"] and v["h2"] >= 0.8 * v0["h2"])
        verdict[name] = "better" if ok else "not better"
    better = [k for k, w in verdict.items() if w == "better"]
    res["verdict"] = verdict
    res["pick"] = max(better, key=lambda k: res["variants"][k]["sum_r"]) if better else "no brake shown to help"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    for name, v in res["variants"].items():
        print("%-14s %-24s | %+.1fR (%+.1fR/yr) fall %.1fR | h1 %+.1fR h2 %+.1fR hold %+.1fR | braked %d skipped %d | "
              "BTC %+.1fR ETH %+.1fR" % (name, verdict.get(name, "-"), v["sum_r"], v["r_per_year"], v["worst_fall_r"],
                                         v["h1"], v["h2"], v["holdout"], v["braked"], v["skipped"],
                                         v["coins"]["BTCUSDT"], v["coins"]["ETHUSDT"]))
    print("PICK", res["pick"])


if __name__ == "__main__":
    main()
