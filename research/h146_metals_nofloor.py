# -*- coding: utf-8 -*-
"""H146 (registered 7 Dec 2026, before this file): gold and silver main books on the live v5.2.15 config (BC through the
engine's own run_book: fast_trend), V0 live sizing clip(0.02 / stop%, 1, 5) against NF min(5, 0.02 / stop%) (no 1x floor).
V0 must equal H138's BC (+52.5R, +$3,911, worst fall -62.8%).

    python research/h146_metals_nofloor.py --fits-dir <folder holding metals/> --out <folder>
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

from engine15 import backtest, live, shadows  # noqa: E402
import h120_forced_and_cap as h120  # noqa: E402
import h126_bounce_add as h126  # noqa: E402
import h137_metals_wait as h137  # noqa: E402

METALS = ("XAUUSD", "XAGUSD")
_lev = backtest.leverage


def lev_nofloor(cfg, price, stop_dist):
    cap = float(cfg.get("leverage_cap", 1.0) or 1.0)
    if not stop_dist or stop_dist != stop_dist or price <= 0:
        return 1.0
    return float(min(cap, cfg.get("risk_per_trade", 0.02) / (stop_dist / price)))


def run(prep, m, nofloor):
    times, n = prep["times"], len(prep["times"])
    ok = np.isfinite(prep["odds"]["live"][m][:, 0])
    lo = max(int(np.argmax(ok)), prep["birth_idx"], 1)
    ev, px = prep["ev"][m], prep["px"][m]
    cfg = live.asset_cfg(m, dict(prep["cfg"]))
    assert cfg.get("fast_trend") is True and cfg["trail_stop"] is True, m
    ax = shadows.aux_from_ev(ev, px)
    backtest.leverage = lev_nofloor if nofloor else _lev
    try:
        b = backtest.run_book(px, prep["odds"]["live"][m], ev["shock"].values, ev["tide"].values,
                              (cfg["barrier_atr"] * ev["atr1h"]).values, cfg, lo, n, bias=ev["htf_bias"].values,
                              guard=ev["release_soon"].values,
                              trail_aux={"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]},
                              ftrend=backtest.fast_trend_of(ev, n))
    finally:
        backtest.leverage = _lev
    tr = b["trades"]
    tr = tr[tr.why_out != "OPEN"].copy()
    s0 = b["stop"][tr.i_in.values.astype(int)]
    risk = tr.qty.values * np.abs(tr.p_in.values - s0)
    alt = cfg.get("risk_per_trade", 0.02) * (tr.equity.values - tr.pnl_usd.values)
    risk = np.where(np.isfinite(risk) & (risk > 0), risk, alt)
    tr["r_mult"] = np.where(risk > 0, tr.pnl_usd.values / np.where(risk > 0, risk, 1), np.nan)
    stop_pct = cfg["stop_units"] * cfg["barrier_atr"] * ev["atr1h"].values.astype(float) / np.asarray(px["close"], float)
    ii = np.clip(tr.i_in.values.astype(int) - 1, 0, n - 1)
    binds = int(np.sum(cfg.get("risk_per_trade", 0.02) / stop_pct[ii] < 1.0))
    return b, tr, lo, binds


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    prep = h120.prep_group("metals", list(METALS), os.path.join(a.fits_dir, "metals"), h126.END, log=print)
    times, n = prep["times"], len(prep["times"])
    mid = int(times.searchsorted(pd.Timestamp(h126.MID, tz="UTC")))
    hold = int(times.searchsorted(pd.Timestamp(h126.HOLD, tz="UTC")))
    res = {"variants": {}}
    for name, nf in (("V0", False), ("NF", True)):
        cell, curves, binds = {}, [], 0
        for m in METALS:
            b, tr, lo, bd = run(prep, m, nf)
            binds += bd
            cell[m] = {k: h137.seg(b, tr, times, lo, z0, z1) for k, (z0, z1) in
                       {"all": (lo, n), "h1": (lo, mid), "h2": (mid, n), "holdout": (hold, n)}.items()}
            curves.append(pd.Series(b["equity"][lo:n], index=times[lo:n]))
        eq = pd.concat(curves, axis=1).ffill().fillna(h137.START).sum(axis=1).values
        pooled = {s: {k: sum(cell[m][s][k] for m in METALS) for k in ("trades", "sum_r", "net_usd")}
                  for s in ("all", "h1", "h2", "holdout")}
        pooled["fall_pct"] = float(np.min(eq / np.maximum.accumulate(eq) - 1) * 100)
        pooled["floor_binds"] = binds
        res["variants"][name] = {"metals": cell, "pooled": pooled}
        p = pooled
        print("%-3s | %d trades %+.1fR $%+.0f | h1 %+.1fR $%+.0f h2 %+.1fR $%+.0f hold %+.1fR $%+.0f | fall %.1f%% | "
              "floor binds on %d entries | gold %+.1fR silver %+.1fR" % (
                  name, p["all"]["trades"], p["all"]["sum_r"], p["all"]["net_usd"], p["h1"]["sum_r"], p["h1"]["net_usd"],
                  p["h2"]["sum_r"], p["h2"]["net_usd"], p["holdout"]["sum_r"], p["holdout"]["net_usd"], p["fall_pct"],
                  binds, cell["XAUUSD"]["all"]["sum_r"], cell["XAGUSD"]["all"]["sum_r"]))
    v0, nf = res["variants"]["V0"]["pooled"], res["variants"]["NF"]["pooled"]
    if v0["floor_binds"] < 50:
        res["verdict"] = "too few cases to judge"
    else:
        ok = (nf["fall_pct"] >= v0["fall_pct"] + 5.0 and nf["h1"]["net_usd"] >= v0["h1"]["net_usd"] - 500
              and nf["h2"]["net_usd"] >= v0["h2"]["net_usd"] - 500)
        res["verdict"] = "better" if ok else "not better"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    print("VERDICT", res["verdict"])


if __name__ == "__main__":
    main()
