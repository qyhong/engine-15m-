# -*- coding: utf-8 -*-
"""H142 (registered 7 Dec 2026, 15:41 UTC, before this file): H139's grid (G) and edge fade (F), owner band, 5-day box,
on a day only when a flat-trend filter passes, read at the day's first bar from closed bars only:
E efficiency |last close - first open| / (H - L) <= 0.25 over the box's days; A daily ADX(14) < 20 (days before);
M 4h EMA20 moved <= 0.2% of price over its last 6 closed 4h bars; X all three. Unfiltered G and F beside as a check.

    python research/h142_metals_flat_grid.py --out <folder>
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

from engine15 import data  # noqa: E402
import h139_metals_box as h139  # noqa: E402

METALS, LOOK = h139.METALS, 5
EFF_MAX, ADX_N, ADX_MAX, EMA_N, EMA_BARS, EMA_MOVE = 0.25, 14, 20.0, 20, 6, 0.002
FILTERS = ("none", "E", "A", "M", "X")
MIN_DAYS = 60


def day_filters(b, days):
    """{filter: bool array per day number}, plus the band-free box width per day number (nan before LOOK days)."""
    o, h, l, c = (b[k].values for k in ("open", "high", "low", "close"))
    starts = np.flatnonzero(np.r_[True, days[1:] != days[:-1]])
    nd = len(starts)
    ends = np.r_[starts[1:], len(c)]
    width, eff = np.full(nd, np.nan), np.full(nd, np.nan)
    for d in range(LOOK, nd):
        a, z = starts[d - LOOK], starts[d]
        H, L = h[a:z].max(), l[a:z].min()
        width[d] = (H - L) / ((H + L) / 2.0)
        eff[d] = abs(c[z - 1] - o[a]) / (H - L) if H > L else np.nan
    # daily ADX(14), Wilder, from the UTC days of the 15m bars; day d reads days before d only
    dh = np.array([h[s:e].max() for s, e in zip(starts, ends)])
    dl = np.array([l[s:e].min() for s, e in zip(starts, ends)])
    dc = np.array([c[e - 1] for e in ends])
    pc = np.r_[np.nan, dc[:-1]]
    tr = np.fmax(dh - dl, np.fmax(np.abs(dh - pc), np.abs(dl - pc)))
    up, dn = np.r_[np.nan, np.diff(dh)], np.r_[np.nan, -np.diff(dl)]
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    w = lambda x: pd.Series(x[1:]).ewm(alpha=1.0 / ADX_N, adjust=False).mean().values  # noqa: E731
    atr, pdi, mdi = w(tr), w(pdm), w(mdm)
    with np.errstate(invalid="ignore", divide="ignore"):
        pdi, mdi = 100 * pdi / atr, 100 * mdi / atr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    adx = np.r_[np.nan, pd.Series(dx).ewm(alpha=1.0 / ADX_N, adjust=False).mean().values]
    adx[: 2 * ADX_N + 1] = np.nan                                # warm-up
    adx_before = np.r_[np.nan, adx[:-1]]                         # day d sees the ADX of day d-1
    # 4h EMA20 from closed 4h bars at each day's first bar
    c4 = b["close"].resample("4h", label="left").last().dropna()
    e4 = c4.ewm(span=EMA_N, adjust=False).mean()
    end4 = c4.index + pd.Timedelta(hours=4)
    move = np.full(nd, np.nan)
    for d in range(nd):
        t = b.index[starts[d]]
        k = int(end4.searchsorted(t, side="right")) - 1           # last 4h bar closed by t
        if k >= EMA_BARS + EMA_N:
            move[d] = abs(e4.iloc[k] - e4.iloc[k - EMA_BARS]) / c[starts[d] - 1]
    with np.errstate(invalid="ignore"):
        f = {"none": np.ones(nd, dtype=bool), "E": eff <= EFF_MAX, "A": adx_before < ADX_MAX, "M": move <= EMA_MOVE}
    f["X"] = f["E"] & f["A"] & f["M"]
    return f, width, starts


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)  # noqa: E731
    t0 = time.time()
    lo_ts, mid_ts, hold_ts = (pd.Timestamp(x, tz="UTC") for x in (h139.START, h139.MID, h139.HOLD))
    hi_ts = pd.Timestamp(h139.END, tz="UTC") + pd.Timedelta(minutes=15)
    band = h139.BANDS["owner"]
    prep = {}
    for m in METALS:
        b = data.load(m)
        b = b[(b.index >= lo_ts) & (b.index <= pd.Timestamp(h139.END, tz="UTC"))]
        days = pd.factorize(b.index.date)[0]
        f, width, starts = day_filters(b, days)
        lo_b, hi_b = band[m]
        in_band = (width >= lo_b) & (width <= hi_b)
        prep[m] = (b, days, f, in_band, b.index[starts])
        say("%s %d bars, %d days; in band %d; pass E %d A %d M %d X %d" % (
            m, len(b), len(starts), int(in_band.sum()), *(int(np.nansum(f[k] & in_band)) for k in "EAMX")))
    res = {"cells": {}}
    for kind in ("G", "F"):
        for fk in FILTERS:
            name = "%s_%s" % (kind, fk)
            cell = {}
            for ck, costs in h139.COSTS.items():
                per, curves = {}, []
                for m in METALS:
                    b, days, f, in_band, dstart = prep[m]
                    px = tuple(b[k].values for k in ("open", "high", "low", "close"))
                    allow = None if fk == "none" else f[fk]
                    tr, eqa, don = h139.run(px, days, kind, band[m], LOOK, costs[m], allow=allow)
                    times = b.index
                    on = in_band & (np.ones(len(in_band), bool) if allow is None else allow)
                    on[:LOOK] = False
                    per[m] = {"days_on": don,
                              "days_on_h1": int((on & (dstart < mid_ts)).sum()),
                              "days_on_h2": int((on & (dstart >= mid_ts)).sum()),
                              "all": h139.seg(tr, times, eqa, lo_ts, hi_ts), "h1": h139.seg(tr, times, eqa, lo_ts, mid_ts),
                              "h2": h139.seg(tr, times, eqa, mid_ts, hi_ts),
                              "holdout": h139.seg(tr, times, eqa, hold_ts, hi_ts),
                              "fall_pct": float(np.nanmin(eqa / np.fmax.accumulate(eqa) - 1) * 100)}
                    curves.append(pd.Series(eqa, index=times))
                eq = pd.concat(curves, axis=1, sort=True).ffill().fillna(h139.EQ0).sum(axis=1).values
                pooled = {s: {k: sum(per[m][s][k] for m in METALS) for k in ("trades", "per_year", "net_usd")}
                          for s in ("all", "h1", "h2", "holdout")}
                pooled["fall_pct"] = float(np.min(eq / np.maximum.accumulate(eq) - 1) * 100)
                pooled["days_on_h1"] = sum(per[m]["days_on_h1"] for m in METALS)
                pooled["days_on_h2"] = sum(per[m]["days_on_h2"] for m in METALS)
                cell[ck] = {"metals": per, "pooled": pooled}
            p = cell["eng"]["pooled"]
            if fk == "none":
                word = "check"
            elif p["days_on_h1"] < MIN_DAYS or p["days_on_h2"] < MIN_DAYS:
                word = "too few days to judge"
            else:
                ok = all(cell[ck]["pooled"][s]["net_usd"] > 0 for ck in h139.COSTS for s in ("h1", "h2", "holdout")) \
                    and all(cell[ck]["pooled"]["fall_pct"] >= -25.0 for ck in h139.COSTS)
                word = "holds" if ok else "does not hold"
            cell["verdict"] = word
            res["cells"][name] = cell
            q = cell["c05"]["pooled"]
            g, s_ = cell["eng"]["metals"]["XAUUSD"], cell["eng"]["metals"]["XAGUSD"]
            say("%-7s %-22s | days on h1 %d h2 %d | %d trades (%.0f/yr) $%+.0f | h1 $%+.0f h2 $%+.0f hold $%+.0f | "
                ".05: h1 $%+.0f h2 $%+.0f hold $%+.0f | fall %.1f%% | gold $%+.0f won %.0f%% silver $%+.0f won %.0f%% "
                "(%.0fs)" % (name, word, p["days_on_h1"], p["days_on_h2"], p["all"]["trades"], p["all"]["per_year"],
                             p["all"]["net_usd"], p["h1"]["net_usd"], p["h2"]["net_usd"], p["holdout"]["net_usd"],
                             q["h1"]["net_usd"], q["h2"]["net_usd"], q["holdout"]["net_usd"], p["fall_pct"],
                             g["all"]["net_usd"], g["all"]["won_pct"] or 0, s_["all"]["net_usd"],
                             s_["all"]["won_pct"] or 0, time.time() - t0))
    held = [k for k, v in res["cells"].items() if v["verdict"] == "holds"]
    res["verdict"] = ", ".join(held) if held else "no sideways strategy shown to hold, with or without a flat-trend filter"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    say("VERDICT %s" % res["verdict"])


if __name__ == "__main__":
    main()
