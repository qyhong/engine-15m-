# -*- coding: utf-8 -*-
"""H139 (registered 6 Dec 2026, 20:20 UTC, before this file): gold and silver in a sideways box. Each UTC day a box from
the previous N trading days' high/low; on when its width is inside the band. G = a 7-line grid (buy below the middle,
sell above, take-profit one step), F = one edge fade (buy L+15%, sell H-15%, take-profit the middle). Stop: a close more
than one step outside the box; everything closes at the next day's first open. Bars only (no engine odds).

    python research/h139_metals_box.py --out <folder>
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

from engine15 import data  # noqa: E402
from engine15.config import CFG  # noqa: E402

METALS = ("XAUUSD", "XAGUSD")
START, END = CFG["birth"], "2026-11-30 23:45"
MID, HOLD = "2023-06-08", "2025-11-11"
BANDS = {"owner": {"XAUUSD": (0.01, 0.055), "XAGUSD": (0.01, 0.11)},
         "tight": {"XAUUSD": (0.01, 0.05), "XAGUSD": (0.01, 0.05)}}
COSTS = {"eng": {m: CFG["asset_cost"][m] for m in METALS}, "c05": {m: 0.0005 for m in METALS}}
EQ0 = 10000.0
STEPS = 6
GRID_UNIT, FADE_SIZE, FADE_EDGE = 0.5, 1.5, 0.15


def run(px, days, kind, band, look, cost, allow=None):
    """-> (trades list of (t_in_idx, pnl_usd), equity array, days_on). allow (H142): per day number, False keeps the box
    off that day; None = every day allowed (H139 as registered)."""
    o, h, l, c = px
    n = len(c)
    eq = EQ0
    eq_arr = np.full(n, np.nan)
    trades = []
    pos = []                                   # open units: dict(side, entry, qty, tp, i_in, line)
    day_start = np.flatnonzero(np.r_[True, days[1:] != days[:-1]])
    ds_set = np.zeros(n, dtype=bool)
    ds_set[day_start] = True
    day_no = np.cumsum(ds_set) - 1
    box, on, lines, armed, days_on = None, False, None, None, 0
    stop_due = False

    def close_unit(u, price):
        nonlocal eq
        pnl = u["side"] * u["qty"] * (price - u["entry"]) - cost * u["qty"] * (u["entry"] + price)
        eq += pnl
        trades.append((u["i_in"], pnl))

    for i in range(n):
        if ds_set[i]:                                        # a new day: close all at this open, draw the box
            for u in pos:
                close_unit(u, o[i])
            pos, stop_due = [], False
            d = day_no[i]
            on = False
            if d >= look:
                a, z = day_start[d - look], i
                H, L = h[a:z].max(), l[a:z].min()
                w = (H - L) / ((H + L) / 2.0)
                if band[0] <= w <= band[1] and (allow is None or bool(allow[d])):
                    on, box, days_on = True, (H, L), days_on + 1
                    step = (H - L) / STEPS
                    if kind == "G":
                        lines = [(L + k * step, 1 if k < 3 else -1) for k in range(STEPS + 1) if k != 3]
                    else:
                        lines = [(L + FADE_EDGE * (H - L), 1), (H - FADE_EDGE * (H - L), -1)]
                    prev = c[i - 1] if i > 0 else o[i]
                    armed = [(prev > lv) if s == 1 else (prev < lv) for lv, s in lines]
                    size_eq = eq
        elif stop_due:                                       # the stop: everything out at this open
            for u in pos:
                close_unit(u, o[i])
            pos, stop_due, on = [], False, False
        if on:
            H, L = box
            step = (H - L) / STEPS
            mid = (H + L) / 2.0
            # take-profits first (units opened in an earlier bar only)
            keep = []
            for u in pos:
                if u["i_in"] < i and ((u["side"] == 1 and h[i] >= u["tp"]) or (u["side"] == -1 and l[i] <= u["tp"])):
                    close_unit(u, max(o[i], u["tp"]) if u["side"] == 1 else min(o[i], u["tp"]))
                else:
                    keep.append(u)
            pos = keep
            busy = {u["line"] for u in pos}
            for k, (lv, s) in enumerate(lines):
                if kind == "F" and pos:
                    break
                if k in busy or not armed[k]:
                    continue
                hit = (s == 1 and l[i] <= lv) or (s == -1 and h[i] >= lv)
                if hit:
                    price = min(o[i], lv) if s == 1 else max(o[i], lv)
                    notional = (GRID_UNIT if kind == "G" else FADE_SIZE) * size_eq
                    tp = (lv + s * step) if kind == "G" else mid
                    pos.append({"side": s, "entry": price, "qty": notional / price, "tp": tp, "i_in": i, "line": k})
                    armed[k] = False
            for k, (lv, s) in enumerate(lines):              # re-arm a free line once the close is back on its side
                if k not in {u["line"] for u in pos} and ((s == 1 and c[i] > lv) or (s == -1 and c[i] < lv)):
                    armed[k] = True
            if c[i] > H + step or c[i] < L - step:
                stop_due = True
        eq_arr[i] = eq + sum(u["side"] * u["qty"] * (c[i] - u["entry"]) for u in pos)
    return trades, eq_arr, days_on


def seg(trades, times, eq_arr, a_ts, z_ts):
    t = [(i, p) for i, p in trades if a_ts <= times[i] < z_ts]
    yrs = max((min(z_ts, times[-1]) - max(a_ts, times[0])).total_seconds() / (365.25 * 86400), 1e-9)
    pn = np.array([p for _, p in t]) if t else np.zeros(0)
    return {"trades": len(t), "per_year": len(t) / yrs, "net_usd": float(pn.sum()),
            "won_pct": float((pn > 0).mean() * 100) if len(pn) else None}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)  # noqa: E731
    t0 = time.time()
    bars = {}
    for m in METALS:
        b = data.load(m)
        b = b[(b.index >= pd.Timestamp(START, tz="UTC")) & (b.index <= pd.Timestamp(END, tz="UTC"))]
        bars[m] = b
        say("%s %d bars %s .. %s" % (m, len(b), b.index[0], b.index[-1]))
    lo_ts, mid_ts, hold_ts = (pd.Timestamp(x, tz="UTC") for x in (START, MID, HOLD))
    hi_ts = pd.Timestamp(END, tz="UTC") + pd.Timedelta(minutes=15)
    res = {"cells": {}}
    for kind in ("G", "F"):
        for bname, band in BANDS.items():
            for look in (5, 3):
                name = "%s_%s_%dd" % (kind, bname, look)
                cell = {}
                for ck, costs in COSTS.items():
                    per, curves = {}, []
                    for m in METALS:
                        b = bars[m]
                        px = tuple(b[k].values for k in ("open", "high", "low", "close"))
                        days = pd.factorize(b.index.date)[0]   # the UTC day of each bar (index unit may be ms)
                        tr, eqa, don = run(px, days, kind, band[m], look, costs[m])
                        times = b.index
                        per[m] = {"days_on": don, "all": seg(tr, times, eqa, lo_ts, hi_ts),
                                  "h1": seg(tr, times, eqa, lo_ts, mid_ts), "h2": seg(tr, times, eqa, mid_ts, hi_ts),
                                  "holdout": seg(tr, times, eqa, hold_ts, hi_ts),
                                  "fall_pct": float(np.nanmin(eqa / np.fmax.accumulate(eqa) - 1) * 100)}
                        curves.append(pd.Series(eqa, index=times))
                    eq = pd.concat(curves, axis=1, sort=True).ffill().fillna(EQ0).sum(axis=1).values
                    pooled = {s: {k: sum(per[m][s][k] for m in METALS) for k in ("trades", "per_year", "net_usd")}
                              for s in ("all", "h1", "h2", "holdout")}
                    pooled["fall_pct"] = float(np.min(eq / np.maximum.accumulate(eq) - 1) * 100)
                    cell[ck] = {"metals": per, "pooled": pooled}
                ok = all(cell[ck]["pooled"][s]["net_usd"] > 0 for ck in COSTS for s in ("h1", "h2", "holdout")) \
                    and all(cell[ck]["pooled"]["fall_pct"] >= -25.0 for ck in COSTS)
                cell["holds"] = bool(ok)
                res["cells"][name] = cell
                p, q = cell["eng"]["pooled"], cell["c05"]["pooled"]
                g, s_ = cell["eng"]["metals"]["XAUUSD"], cell["eng"]["metals"]["XAGUSD"]
                say("%-16s holds %-5s | days on gold %d silver %d | %d trades (%.0f/yr) $%+.0f | h1 $%+.0f h2 $%+.0f "
                    "hold $%+.0f | .05: h1 $%+.0f h2 $%+.0f hold $%+.0f | fall %.1f%% | gold $%+.0f won %.0f%% silver "
                    "$%+.0f won %.0f%% (%.0fs)" % (
                        name, ok, g["days_on"], s_["days_on"], p["all"]["trades"], p["all"]["per_year"],
                        p["all"]["net_usd"], p["h1"]["net_usd"], p["h2"]["net_usd"], p["holdout"]["net_usd"],
                        q["h1"]["net_usd"], q["h2"]["net_usd"], q["holdout"]["net_usd"], p["fall_pct"],
                        g["all"]["net_usd"], g["all"]["won_pct"] or 0, s_["all"]["net_usd"], s_["all"]["won_pct"] or 0,
                        time.time() - t0))
    main_cells = [k for k in res["cells"] if k.endswith("_5d")]
    held = [k for k in main_cells if res["cells"][k]["holds"]]
    res["verdict"] = ", ".join(held) if held else "no sideways strategy shown to hold"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    say("VERDICT %s" % res["verdict"])


if __name__ == "__main__":
    main()
