# -*- coding: utf-8 -*-
"""H140 (registered 6 Dec 2026, 21:12 UTC, before this file): extra long rules on BTC and ETH beside today's path (A,
H135: the trail book's long setups at BTC 5.0 / ETH 3.0 opening Lead). P pullback to the 1h EMA20 in a fast up trend,
K 24h breakout in a fast up trend, R 1h RSI back above 30 over the daily EMA50, T every trail-book long opened in a
fast up trend. P/K/R: next open, the engine's stop (2 x 1.5 x ATR1h), the trail book's trailing stop. Research only.

    python research/h140_more_longs.py --h133 <folder with trades_live_*.csv> --out <folder>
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

from engine15 import data, evcache, exits, shadows  # noqa: E402
import h126_bounce_add as h126  # noqa: E402

COINS = ("BTCUSDT", "ETHUSDT")
BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}
START, COST, STOP_ATR1H = "2020-02-05", 0.0010, 3.0
MID_MS, HOLD_MS, END_MS, START_MS = (pd.Timestamp(d, tz="UTC").value // 10 ** 6
                                     for d in (h126.MID, h126.HOLD, h126.END, START))
YEARS = (END_MS - START_MS) / (365.25 * 86400e3)


def load(coin):
    st = evcache.AssetStore(os.path.join(evcache.CACHE_DIR, "crypto", coin))
    assert st.load(), coin
    full = pd.DatetimeIndex(pd.to_datetime(st.times_ms(), unit="ms", utc=True))
    ev = st.frame(full)
    b = data.load(coin).reindex(full)
    px = {k: b[k].values.astype(float) for k in ("open", "high", "low", "close")}
    ms = np.asarray(st.times_ms(), dtype=np.int64)
    return full, ms, ev, px


def fast_up(ev):
    p, e, s = (ev[k].values.astype(float) for k in ("px", "ma_4h_ema20_px", "ma_4h_ema20_slope"))
    with np.errstate(invalid="ignore"):
        return (p > e) & (s > 0)


def signals(ev, px):
    c, h, l = px["close"], px["high"], px["low"]
    up = fast_up(ev)
    e1 = ev["ma_1h_ema20_px"].values.astype(float)
    with np.errstate(invalid="ignore"):
        prev_above = np.r_[False, c[:-1] > e1[:-1]]
        P = up & prev_above & (l <= e1) & (c > e1)
        hi96 = pd.Series(h).shift(1).rolling(96).max().values
        K = up & (c > hi96)
        rsi = ev["tq_rsi1h"].values.astype(float)
        R = (c > ev["ma_1d_ema50_px"].values.astype(float)) & np.r_[False, rsi[:-1] <= 30] & (rsi > 30)
    return {"P": P, "K": K, "R": R}


def simulate(sig, px, ms, ev, lo, hi, coin):
    o, h, l, c = px["open"], px["high"], px["low"], px["close"]
    ax = shadows.aux_from_ev(ev, px)
    atr1h, atr15, swl = ev["atr1h"].values.astype(float), ax["atr15"], ax["sw_lo"]
    rows, pos, i = [], False, lo
    entry = stop = stop0 = np.nan
    on, t_in, k = False, 0, 0
    while i < hi - 1:
        if pos:
            if l[i] <= stop:                                     # the stop, before the trail moves (run_book's order)
                ex = min(o[i], stop)
                r = ((ex - entry) - COST * (entry + ex)) / (entry - stop0)
                rows.append((t_in, int(ms[i]), entry, ex, stop0, r, "TRAIL" if on else "STOP", coin))
                pos = False
            else:
                on, stop = exits.trail_step(1, entry, stop, stop0, on, h[i], l[i], c[i], atr15[i], swl[i])
        if not pos and sig[i] and atr1h[i] == atr1h[i] and atr1h[i] > 0:
            entry = o[i + 1]
            stop0 = stop = entry - STOP_ATR1H * atr1h[i]
            on, t_in, pos = False, int(ms[i + 1]), True
            i += 1
            continue                                             # bar i+1: its stop check runs at the loop top
        i += 1
    return pd.DataFrame(rows, columns=["t_in_ms", "t_out_ms", "p_in", "p_out", "stop0", "r_mult", "why_out", "coin"])


def stats(x):
    out = {"n": int(len(x)), "sum_r": float(x.r_mult.sum()), "r_per_year": float(x.r_mult.sum() / YEARS),
           "per_year": float(len(x) / YEARS), "won_pct": float((x.r_mult > 0).mean() * 100) if len(x) else None,
           "worst_fall_r": h126.fall_r(x.t_out_ms.values, x.r_mult.values) if len(x) else 0.0}
    for k, sel in (("h1", x.t_in_ms < MID_MS), ("h2", x.t_in_ms >= MID_MS), ("holdout", x.t_in_ms >= HOLD_MS)):
        out[k] = {"n": int(sel.sum()), "sum_r": float(x[sel].r_mult.sum())}
    for cn in COINS:
        y = x[x.coin == cn]
        out[cn] = {"n": int(len(y)), "sum_r": float(y.r_mult.sum()),
                   "h1": float(y[y.t_in_ms < MID_MS].r_mult.sum()), "h2": float(y[y.t_in_ms >= MID_MS].r_mult.sum())}
    return out


def outside(x, a):
    """x's setups whose entry falls while A holds no long on that coin."""
    keep = np.ones(len(x), dtype=bool)
    for cn in COINS:
        ai = a[a.coin == cn]
        s, e = ai.t_in_ms.values, ai.t_out_ms.values
        for j in np.flatnonzero(x.coin.values == cn):
            t = x.t_in_ms.values[j]
            if ((s <= t) & (t < e)).any():
                keep[j] = False
    return x[keep]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--h133", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)  # noqa: E731
    cand = {k: [] for k in ("P", "K", "R", "T")}
    A = []
    for coin in COINS:
        full, ms, ev, px = load(coin)
        rsi = ev["tq_rsi1h"].dropna()
        say("%s rsi1h range %.1f..%.1f median %.1f" % (coin, rsi.min(), rsi.max(), rsi.median()))
        assert 0 <= rsi.min() and rsi.max() <= 100
        lo = int(np.searchsorted(ms, START_MS))
        hi = int(np.searchsorted(ms, END_MS, side="right"))
        for k, s in signals(ev, px).items():
            t = simulate(s, px, ms, ev, lo, hi, coin)
            t = t[(t.t_in_ms >= START_MS) & (t.t_in_ms <= END_MS)]
            cand[k].append(t)
        tr = pd.read_csv(os.path.join(a.h133, "trades_live_%s.csv" % coin))
        tr = tr[(tr.side == 1) & (tr.t_in_ms >= START_MS) & (tr.t_in_ms <= END_MS)].copy()
        tr["coin"] = coin
        A.append(tr[tr.lead_dir >= BARS[coin]])
        up = fast_up(ev)
        j = np.clip(np.searchsorted(ms, tr.t_in_ms.values) - 1, 0, len(ms) - 1)   # the last close before the fill
        cand["T"].append(tr[up[j]])
    A = pd.concat(A, ignore_index=True)
    res = {"A": stats(A), "cands": {}}
    a_h = res["A"]
    say("A today's path: %d (%.0f/yr) %+.1fR h1 %+.1fR h2 %+.1fR hold %+.1fR won %.0f%%" % (
        a_h["n"], a_h["per_year"], a_h["sum_r"], a_h["h1"]["sum_r"], a_h["h2"]["sum_r"], a_h["holdout"]["sum_r"],
        a_h["won_pct"]))
    for k in ("P", "K", "R", "T"):
        x = pd.concat(cand[k], ignore_index=True)
        x.to_csv(os.path.join(a.out, "trades_%s.csv" % k), index=False)
        s = stats(x)
        add = outside(x, A)
        u = stats(pd.concat([A[["t_in_ms", "t_out_ms", "r_mult", "coin"]], add[["t_in_ms", "t_out_ms", "r_mult", "coin"]]],
                            ignore_index=True))
        holds = s["h1"]["sum_r"] > 0 and s["h2"]["sum_r"] > 0
        adds = u["h1"]["sum_r"] > a_h["h1"]["sum_r"] and u["h2"]["sum_r"] > a_h["h2"]["sum_r"]
        res["cands"][k] = {"alone": s, "added_n": int(len(add)), "added_per_year": float(len(add) / YEARS),
                           "with_A": u, "overlap_pct": float(100 * (1 - len(add) / max(len(x), 1))),
                           "holds": bool(holds), "adds": bool(adds)}
        say("%s holds %-5s adds %-5s | alone %d (%.0f/yr) %+.1fR (%.1fR/yr) won %.0f%% fall %.1fR | h1 %+.1fR h2 %+.1fR "
            "hold %+.1fR | BTC %+.1fR ETH %+.1fR | added %d (%.0f/yr), A+it h1 %+.1fR h2 %+.1fR hold %+.1fR" % (
                k, holds, adds, s["n"], s["per_year"], s["sum_r"], s["r_per_year"], s["won_pct"] or 0,
                s["worst_fall_r"], s["h1"]["sum_r"], s["h2"]["sum_r"], s["holdout"]["sum_r"], s["BTCUSDT"]["sum_r"],
                s["ETHUSDT"]["sum_r"], len(add), len(add) / YEARS, u["h1"]["sum_r"], u["h2"]["sum_r"],
                u["holdout"]["sum_r"]))
    ok = [k for k, v in res["cands"].items() if v["holds"] and v["adds"]]
    res["verdict"] = max(ok, key=lambda k: res["cands"][k]["added_per_year"]) if ok else \
        "no extra long rule shown to hold"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    say("VERDICT %s" % res["verdict"])


if __name__ == "__main__":
    main()
