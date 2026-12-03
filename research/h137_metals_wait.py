# -*- coding: utf-8 -*-
"""H137 (registered 3 Dec 2026, 16:34 UTC, before this file): the main engine's gold and silver books after a
trailing-stop exit. V0 live (the wait for a 5-pt signal has no end), V1 no wait, V2/V3 the wait ends after 96/384 flat
sessions (research key trail_wait_max), V4 the wait with a 3-pt entry bar. The main book through backtest.run_book
exactly as live.step calls it (trail arrays from shadows.aux_from_ev), odds mixed as live. Research only.

    python research/h137_metals_wait.py --fits-dir <folder holding metals/> --out <folder>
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

from engine15 import backtest, data, live, shadows  # noqa: E402
import h120_forced_and_cap as h120  # noqa: E402
import h126_bounce_add as h126  # noqa: E402

METALS = ("XAUUSD", "XAGUSD")
VARIANTS = (("V0_live", {}), ("V1_no_wait", {"trail_wait": False}), ("V2_wait_96", {"trail_wait_max": 96}),
            ("V3_wait_384", {"trail_wait_max": 384}), ("V4_bar3", {"theta_enter": 0.03}))
C05 = 0.0005
START = shadows.START_EQUITY


def book(prep, a, extra, cost_mult=1.0):
    n = len(prep["times"])
    ok = np.isfinite(prep["odds"]["live"][a][:, 0])
    lo = max(int(np.argmax(ok)) if ok.any() else n, prep["birth_idx"], 1)
    ev, px = prep["ev"][a], prep["px"][a]
    cfg = live.asset_cfg(a, dict(prep["cfg"]))
    assert cfg["trail_stop"] is True and cfg["trail_wait"] is True and not cfg["be_t1"], a
    cfg.update(extra)
    ax = shadows.aux_from_ev(ev, px)
    aux = {"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]}
    b = backtest.run_book(px, prep["odds"]["live"][a], ev["shock"].values, ev["tide"].values,
                          (cfg["barrier_atr"] * ev["atr1h"]).values, cfg, lo, n, cost_mult=cost_mult,
                          bias=ev["htf_bias"].values, guard=ev["release_soon"].values, trail_aux=aux)
    tr = b["trades"]
    tr = tr[tr.why_out != "OPEN"].copy()
    s0 = b["stop"][tr.i_in.values.astype(int)]
    risk = tr.qty.values * np.abs(tr.p_in.values - s0)
    alt = cfg.get("risk_per_trade", 0.02) * (tr.equity.values - tr.pnl_usd.values)   # no stop on record: the budget
    risk = np.where(np.isfinite(risk) & (risk > 0), risk, alt)
    tr["r_mult"] = np.where(risk > 0, tr.pnl_usd.values / np.where(risk > 0, risk, 1), np.nan)
    tms = data.to_ms(prep["times"])
    tr["t_in_ms"] = tms[tr.i_in.values.astype(int)]
    tr["coin"] = a
    return b, tr, lo


def seg(b, tr, times, lo, z_lo, z_hi):
    a, z = max(z_lo, lo), z_hi
    t = tr[(tr.i_in >= a) & (tr.i_in < z)]
    yrs = (times[z - 1] - times[a]).total_seconds() / (365.25 * 86400)
    eq = b["equity"]
    base = eq[a - 1] if np.isfinite(eq[a - 1]) else START
    held = b["held"][a:z]
    run = best = 0
    for h in held:
        run = run + 1 if h == 0 else 0
        best = max(best, run)
    return {"trades": int(len(t)), "per_year": float(len(t) / yrs), "sum_r": float(np.nansum(t.r_mult)),
            "won_pct": float((t.pnl_usd > 0).mean() * 100) if len(t) else None, "net_usd": float(eq[z - 1] - base),
            "flat_pct": float((held == 0).mean() * 100), "longest_flat_sessions": int(best),
            "by_word": {str(k): int(v) for k, v in t.why_in.value_counts().items()}}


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
    for name, extra in VARIANTS:
        cell, curves = {}, []
        for m in METALS:
            out = {}
            for ck, mult in (("eng", 1.0), ("c05", None)):
                cm = mult if mult else C05 / live.asset_cfg(m, dict(prep["cfg"]))["cost_side"]
                b, tr, lo = book(prep, m, extra, cm)
                tr.to_csv(os.path.join(a.out, "trades_%s_%s_%s.csv" % (name, m, ck)), index=False)
                out[ck] = {"all": seg(b, tr, times, lo, lo, n), "h1": seg(b, tr, times, lo, lo, mid),
                           "h2": seg(b, tr, times, lo, mid, n), "holdout": seg(b, tr, times, lo, hold, n)}
                if ck == "eng":
                    curves.append(pd.Series(b["equity"][lo:n], index=times[lo:n]))
                    out["state_end"] = {k: b["state"].get(k) for k in ("pos", "idle", "wait_signal")}
            cell[m] = out
            say("%s %s done (%.0fs)" % (name, m, time.time() - t0))
        eq = pd.concat(curves, axis=1).ffill().fillna(START).sum(axis=1).values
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
        else "no shorter wait shown to help"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    for name, v in res["variants"].items():
        p = v["pooled"]
        say("%-12s better %-5s | all %4d (%.0f/yr) %+.1fR $%+.0f flat %.0f%% longest %d | h1 %+.1fR h2 %+.1fR hold %+.1fR "
            "(%d) | .05: all %+.1fR h1 %+.1f h2 %+.1f | fall %.1f%% | gold %+.1fR silver %+.1fR | %s" % (
                name, better.get(name, "-"), p["eng"]["all"]["trades"], p["eng"]["all"]["per_year"],
                p["eng"]["all"]["sum_r"], p["eng"]["all"]["net_usd"], p["eng"]["all"]["flat_pct_mean"],
                p["eng"]["all"]["longest_flat_sessions_max"], p["eng"]["h1"]["sum_r"], p["eng"]["h2"]["sum_r"],
                p["eng"]["holdout"]["sum_r"], p["eng"]["holdout"]["trades"], p["c05"]["all"]["sum_r"],
                p["c05"]["h1"]["sum_r"], p["c05"]["h2"]["sum_r"], p["worst_fall_pct"],
                v["metals"]["XAUUSD"]["eng"]["all"]["sum_r"], v["metals"]["XAGUSD"]["eng"]["all"]["sum_r"],
                {m: v["metals"][m]["state_end"] for m in METALS}))
    say("VERDICT %s" % res["verdict"])


if __name__ == "__main__":
    main()
