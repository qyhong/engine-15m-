# -*- coding: utf-8 -*-
"""H138 (registered 6 Dec 2026, 20:20 UTC, before this file): gold and silver main books after a trailing-stop exit,
live v5.2.14 (the wait ends after 96 flat sessions). Fixes, through a wrapper around policy.decide in THIS script only
(no engine file changes): A follow the jump (1 daily ATR from the exit close), B faster trend eyes (4h EMA20 side and
slope), C no new position against that fast trend, BC both. Same book, halves, holdout and verdict as H137.

    python research/h138_metals_reentry.py --fits-dir <folder holding metals/> --out <folder>
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

from engine15 import backtest, live, policy  # noqa: E402
import h120_forced_and_cap as h120  # noqa: E402
import h126_bounce_add as h126  # noqa: E402
import h137_metals_wait as h137  # noqa: E402

METALS = h137.METALS
VARIANTS = ("V0_live", "A_jump", "B_fast_trend", "C_no_fight", "BC")
JUMP_ATR = 1.0
_base_decide = policy.decide
CTX = {}


def fast_trend(ev):
    px, ema, sl = ev["px"].values, ev["ma_4h_ema20_px"].values, ev["ma_4h_ema20_slope"].values
    up = (px > ema) & (sl > 0)
    dn = (px < ema) & (sl < 0)
    return np.where(up, 1, np.where(dn, -1, 0)).astype(int)


def wrapped(pos, idle, p_up, p_down, shock, tide, cfg, bias=0, guard=False):
    """run_book calls decide once per bar, in order from lo: CTX["i"] is that bar."""
    c = CTX
    i = c["i"]
    c["i"] += 1
    if c["prev_pos"] != 0 and pos == 0:                       # the trade left at this bar
        c["exit_c"] = c["close"][i]
    c["prev_pos"] = pos
    a, target, why = _base_decide(pos, idle, p_up, p_down, shock, tide, cfg, bias=bias, guard=guard)
    mode = c["mode"]
    if mode == "V0_live":
        return a, target, why
    ft = int(c["trend"][i])
    in_wait = pos == 0 and a == policy.FORCED and idle > cfg["idle_max"]
    if in_wait and mode == "A_jump" and c["exit_c"] is not None:
        atr = c["atr_d"][i]
        mv = c["close"][i] - c["exit_c"]
        if atr == atr and atr > 0 and abs(mv) >= JUMP_ATR * atr:
            return policy.ENTER, (1 if mv > 0 else -1), "h138_jump"
    if in_wait and mode in ("B_fast_trend", "BC") and ft != 0:
        return policy.ENTER, ft, "h138_fast_trend"
    if mode in ("C_no_fight", "BC") and ft != 0 and a in (policy.ENTER, policy.FORCED, policy.FLIP) and target == -ft:
        return (policy.IDLE, 0, "h138_no_fight") if pos == 0 else (policy.HOLD, pos, "h138_no_fight_hold")
    return a, target, why


def book(prep, a, mode, cost_mult=1.0):
    n = len(prep["times"])
    ok = np.isfinite(prep["odds"]["live"][a][:, 0])
    lo = max(int(np.argmax(ok)) if ok.any() else n, prep["birth_idx"], 1)
    ev = prep["ev"][a]
    cfg = live.asset_cfg(a, dict(prep["cfg"]))
    assert cfg.get("trail_wait_max") == 96, (a, cfg.get("trail_wait_max"))
    CTX.clear()
    CTX.update(i=lo, mode=mode, close=prep["px"][a]["close"], trend=fast_trend(ev), atr_d=ev["ma_1d_atr"].values,
               exit_c=None, prev_pos=0)
    policy.decide = wrapped
    try:
        b, tr, lo2 = h137.book(prep, a, {}, cost_mult)
    finally:
        policy.decide = _base_decide
    assert CTX["i"] == n, (CTX["i"], n)                       # one call per bar, as assumed
    return b, tr, lo2


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)  # noqa: E731
    t0 = time.time()
    prep = h120.prep_group("metals", list(METALS), os.path.join(a.fits_dir, "metals"), h126.END, log=say)
    times = prep["times"]
    n = len(times)
    mid = int(times.searchsorted(pd.Timestamp(h126.MID, tz="UTC")))
    hold = int(times.searchsorted(pd.Timestamp(h126.HOLD, tz="UTC")))
    res = {"end": h126.END, "variants": {}}
    for name in VARIANTS:
        cell, curves = {}, []
        for m in METALS:
            out = {}
            for ck, mult in (("eng", 1.0), ("c05", None)):
                cm = mult if mult else h137.C05 / live.asset_cfg(m, dict(prep["cfg"]))["cost_side"]
                b, tr, lo = book(prep, m, name, cm)
                tr.to_csv(os.path.join(a.out, "trades_%s_%s_%s.csv" % (name, m, ck)), index=False)
                out[ck] = {"all": h137.seg(b, tr, times, lo, lo, n), "h1": h137.seg(b, tr, times, lo, lo, mid),
                           "h2": h137.seg(b, tr, times, lo, mid, n), "holdout": h137.seg(b, tr, times, lo, hold, n)}
                if ck == "eng":
                    curves.append(pd.Series(b["equity"][lo:n], index=times[lo:n]))
                    out["state_end"] = {k: b["state"].get(k) for k in ("pos", "idle", "wait_signal")}
            cell[m] = out
            say("%s %s done (%.0fs)" % (name, m, time.time() - t0))
        eq = pd.concat(curves, axis=1).ffill().fillna(h137.START).sum(axis=1).values
        pooled = {}
        for ck in ("eng", "c05"):
            pooled[ck] = {}
            for s in ("all", "h1", "h2", "holdout"):
                xs = [cell[m][ck][s] for m in METALS]
                pooled[ck][s] = {"trades": sum(x["trades"] for x in xs), "per_year": sum(x["per_year"] for x in xs),
                                 "sum_r": sum(x["sum_r"] for x in xs), "net_usd": sum(x["net_usd"] for x in xs),
                                 "flat_pct_mean": float(np.mean([x["flat_pct"] for x in xs])),
                                 "longest_flat_sessions_max": max(x["longest_flat_sessions"] for x in xs)}
        pooled["worst_fall_pct"] = float(np.min(eq / np.maximum.accumulate(eq) - 1.0) * 100)
        res["variants"][name] = {"metals": cell, "pooled": pooled}
    v0 = res["variants"]["V0_live"]["pooled"]
    better = {}
    for name, v in res["variants"].items():
        if name == "V0_live":
            continue
        p = v["pooled"]
        better[name] = bool(p["eng"]["h1"]["sum_r"] > v0["eng"]["h1"]["sum_r"]
                            and p["eng"]["h2"]["sum_r"] > v0["eng"]["h2"]["sum_r"]
                            and p["worst_fall_pct"] >= v0["worst_fall_pct"] - 5.0)
    ok = [k for k in better if better[k]]
    res["better"] = better
    res["verdict"] = max(ok, key=lambda k: res["variants"][k]["pooled"]["eng"]["all"]["per_year"]) if ok \
        else "no re-entry fix shown to help"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    for name, v in res["variants"].items():
        p = v["pooled"]
        say("%-12s better %-5s | all %4d (%.0f/yr) %+.1fR $%+.0f flat %.0f%% | h1 %+.1fR $%+.0f h2 %+.1fR $%+.0f "
            "hold %+.1fR $%+.0f (%d) | .05: h1 %+.1fR h2 %+.1fR hold %+.1fR | fall %.1f%% | gold %+.1fR silver %+.1fR" % (
                name, better.get(name, "-"), p["eng"]["all"]["trades"], p["eng"]["all"]["per_year"],
                p["eng"]["all"]["sum_r"], p["eng"]["all"]["net_usd"], p["eng"]["all"]["flat_pct_mean"],
                p["eng"]["h1"]["sum_r"], p["eng"]["h1"]["net_usd"], p["eng"]["h2"]["sum_r"], p["eng"]["h2"]["net_usd"],
                p["eng"]["holdout"]["sum_r"], p["eng"]["holdout"]["net_usd"], p["eng"]["holdout"]["trades"],
                p["c05"]["h1"]["sum_r"], p["c05"]["h2"]["sum_r"], p["c05"]["holdout"]["sum_r"], p["worst_fall_pct"],
                v["metals"]["XAUUSD"]["eng"]["all"]["sum_r"], v["metals"]["XAGUSD"]["eng"]["all"]["sum_r"]))
    say("VERDICT %s" % res["verdict"])


if __name__ == "__main__":
    main()
