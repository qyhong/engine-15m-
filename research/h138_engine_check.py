# -*- coding: utf-8 -*-
"""H138 check before v5.2.15 goes live: the BC variant through the ENGINE's own code (live.asset_cfg sets fast_trend
on gold and silver; backtest.fast_trend_of; run_book's ftrend), no wrapper. Must match h138_metals_reentry.py's BC.

    python research/h138_engine_check.py --fits-dir <folder holding metals/>
"""
import argparse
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    a = ap.parse_args()
    prep = h120.prep_group("metals", list(h137.METALS), os.path.join(a.fits_dir, "metals"), h126.END, log=print)
    times, n = prep["times"], len(prep["times"])
    mid = int(times.searchsorted(pd.Timestamp(h126.MID, tz="UTC")))
    hold = int(times.searchsorted(pd.Timestamp(h126.HOLD, tz="UTC")))
    tot = {"all": 0.0, "h1": 0.0, "h2": 0.0, "holdout": 0.0}
    for m in h137.METALS:
        ok = np.isfinite(prep["odds"]["live"][m][:, 0])
        lo = max(int(np.argmax(ok)), prep["birth_idx"], 1)
        ev, px = prep["ev"][m], prep["px"][m]
        cfg = live.asset_cfg(m, dict(prep["cfg"]))
        assert cfg["fast_trend"] is True and cfg["trail_wait_max"] == 96
        ax = shadows.aux_from_ev(ev, px)
        b = backtest.run_book(px, prep["odds"]["live"][m], ev["shock"].values, ev["tide"].values,
                              (cfg["barrier_atr"] * ev["atr1h"]).values, cfg, lo, n, bias=ev["htf_bias"].values,
                              guard=ev["release_soon"].values,
                              trail_aux={"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]},
                              ftrend=backtest.fast_trend_of(ev, n))
        tr = b["trades"]
        tr = tr[tr.why_out != "OPEN"].copy()
        s0 = b["stop"][tr.i_in.values.astype(int)]
        risk = tr.qty.values * np.abs(tr.p_in.values - s0)
        alt = cfg.get("risk_per_trade", 0.02) * (tr.equity.values - tr.pnl_usd.values)
        risk = np.where(np.isfinite(risk) & (risk > 0), risk, alt)
        tr["r_mult"] = np.where(risk > 0, tr.pnl_usd.values / np.where(risk > 0, risk, 1), np.nan)
        for k, (z0, z1) in {"all": (lo, n), "h1": (lo, mid), "h2": (mid, n), "holdout": (hold, n)}.items():
            t = tr[(tr.i_in >= max(z0, lo)) & (tr.i_in < z1)]
            tot[k] += float(np.nansum(t.r_mult))
        print(m, "trades", len(tr), "sumR %+.1f" % np.nansum(tr.r_mult), "end state", {k: b["state"].get(k) for k in
                                                                                        ("pos", "idle", "why_in")})
    print("ENGINE BC pooled", {k: round(v, 1) for k, v in tot.items()})


if __name__ == "__main__":
    main()
