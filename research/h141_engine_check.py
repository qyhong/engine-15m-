# -*- coding: utf-8 -*-
"""H141 check before v5.2.16 goes live: F1 + F3 on the BTC and ETH main books through the ENGINE's own code
(live.asset_cfg sets size_by_stop and monthly_support; monthly.near_support; run_book's msupport), no wrapper. Must match
h141_far_stops.py's F13 (-35.6R, -$10,517, worst fall -66.0%).

    python research/h141_engine_check.py --fits-dir <folder holding crypto/>
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

from engine15 import backtest, live, monthly, shadows  # noqa: E402
import h120_forced_and_cap as h120  # noqa: E402
import h126_bounce_add as h126  # noqa: E402
import h137_metals_wait as h137  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    a = ap.parse_args()
    coins = ("BTCUSDT", "ETHUSDT")
    prep = h120.prep_group("crypto", list(coins), os.path.join(a.fits_dir, "crypto"), h126.END, log=print)
    times, n = prep["times"], len(prep["times"])
    mid = int(times.searchsorted(pd.Timestamp(h126.MID, tz="UTC")))
    tot_r, tot_usd, curves = {"all": 0.0, "h1": 0.0, "h2": 0.0}, {"all": 0.0, "h1": 0.0, "h2": 0.0}, []
    for m in coins:
        ok = np.isfinite(prep["odds"]["live"][m][:, 0])
        lo = max(int(np.argmax(ok)), prep["birth_idx"], 1)
        ev, px = prep["ev"][m], prep["px"][m]
        cfg = live.asset_cfg(m, dict(prep["cfg"]))
        assert cfg["size_by_stop"] is True and cfg["monthly_support"] is True
        ax = shadows.aux_from_ev(ev, px)
        b = backtest.run_book(px, prep["odds"]["live"][m], ev["shock"].values, ev["tide"].values,
                              (cfg["barrier_atr"] * ev["atr1h"]).values, cfg, lo, n, bias=ev["htf_bias"].values,
                              guard=ev["release_soon"].values,
                              trail_aux={"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]},
                              msupport=monthly.near_support(m, times, px["close"]))
        tr = b["trades"]
        tr = tr[tr.why_out != "OPEN"].copy()
        s0 = b["stop"][tr.i_in.values.astype(int)]
        risk = tr.qty.values * np.abs(tr.p_in.values - s0)
        alt = cfg.get("risk_per_trade", 0.02) * (tr.equity.values - tr.pnl_usd.values)
        risk = np.where(np.isfinite(risk) & (risk > 0), risk, alt)
        r = np.where(risk > 0, tr.pnl_usd.values / np.where(risk > 0, risk, 1), np.nan)
        tr["r_mult"] = r
        for k, (z0, z1) in {"all": (lo, n), "h1": (lo, mid), "h2": (mid, n)}.items():
            tot_usd[k] += h137.seg(b, tr, times, lo, max(z0, lo), z1)["net_usd"]
        tot_r["all"] += float(np.nansum(r))
        tot_r["h1"] += float(np.nansum(r[tr.i_in.values < mid]))
        tot_r["h2"] += float(np.nansum(r[tr.i_in.values >= mid]))
        curves.append(pd.Series(b["equity"][lo:n], index=times[lo:n]))
        print(m, "trades", len(tr), "sumR %+.1f" % np.nansum(r))
    eq = pd.concat(curves, axis=1).ffill().fillna(h137.START).sum(axis=1).values
    print("ENGINE F13 R", {k: round(v, 1) for k, v in tot_r.items()}, "USD", {k: round(v) for k, v in tot_usd.items()},
          "fall %.1f%%" % (np.min(eq / np.maximum.accumulate(eq) - 1) * 100))


if __name__ == "__main__":
    main()
