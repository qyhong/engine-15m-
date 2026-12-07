# -*- coding: utf-8 -*-
"""H141 (registered 7 Dec 2026, 11:53 UTC, before this file): BTC and ETH main books (live v5.2.15 config) with
F1 size by the stop (<= 1x, a stop-out loses about 2%), F2 no new position with a stop more than 6% away, F3 no new
short within 3% above a monthly EMA/SMA 5/10/20/25/50/100 (closed months), F23, F123. Wrappers in THIS script only
(policy.decide, backtest.leverage); no engine file changes. Same halves and holdout as H137/H138.

    python research/h141_far_stops.py --fits-dir <folder holding crypto/> --monthly <folder with the month files> --out <f>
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

COINS = ("BTCUSDT", "ETHUSDT")
VARIANTS = ("V0_live", "F1_size", "F2_far", "F3_monthly", "F23", "F123", "F13")   # F13: added after the result, descriptive only
MA_N = (5, 10, 20, 25, 50, 100)
FAR, BAND, RISK = 0.06, 0.03, 0.02
_decide, _lev = policy.decide, backtest.leverage
CTX = {}


def monthly_closes(folder, coin):
    b = pd.read_csv(os.path.join(folder, "binance_%s_monthly.csv" % coin))
    s = pd.Series(b.close.values.astype(float), index=pd.to_datetime(b.open_ms, unit="ms", utc=True))
    if coin == "BTCUSDT":                                         # before Binance (Aug 2017): Bitstamp BTC/USD
        d = pd.read_csv(os.path.join(folder, "bitstamp_btcusd_daily.csv"))
        ds = pd.Series(d.close.values.astype(float), index=pd.to_datetime(d.ts, unit="s", utc=True))
        m = ds.resample("MS").last().dropna()
        s = pd.concat([m[m.index < s.index[0]], s])
    return s.sort_index()


def month_levels(closes):
    """{year * 12 + month: [levels from closed months before it]}."""
    out = {}
    for k, mstart in enumerate(closes.index):
        c = closes.iloc[:k]                                       # closed months before this one
        lv = []
        for n in MA_N:
            if len(c) >= n:
                lv.append(float(c.ewm(span=n, adjust=False).mean().iloc[-1]))
                lv.append(float(c.rolling(n).mean().iloc[-1]))
        out[mstart.year * 12 + mstart.month] = lv
    return out


def near_support(times, close, levels):
    """True where the close is between a monthly level and 3% above it."""
    mon = np.asarray(times.year * 12 + times.month)
    out = np.zeros(len(close), dtype=bool)
    for m in np.unique(mon):
        lv = np.array(levels.get(int(m), []))
        if not len(lv):
            continue
        sel = np.flatnonzero(mon == m)
        c = close[sel][:, None]
        out[sel] = ((c >= lv[None, :]) & (c <= lv[None, :] * (1 + BAND))).any(axis=1)
    return out


def wrapped(pos, idle, p_up, p_down, shock, tide, cfg, bias=0, guard=False):
    c = CTX
    i = c["i"]
    c["i"] += 1
    a, target, why = _decide(pos, idle, p_up, p_down, shock, tide, cfg, bias=bias, guard=guard)
    if a not in (policy.ENTER, policy.FORCED, policy.FLIP) or target == 0:
        return a, target, why
    block = None
    if c["far"] and c["stop_pct"][i] == c["stop_pct"][i] and c["stop_pct"][i] > FAR:
        block = "far"
    elif c["monthly"] and target == -1 and c["near"][i]:
        block = "monthly"
    if block is None:
        return a, target, why
    c["blocked"][block] += 1
    if c["lo_mid"] is not None:
        c["blocked_h"][block]["h1" if i < c["lo_mid"] else "h2"] += 1
    return (policy.IDLE, 0, "h141_" + block) if pos == 0 else (policy.HOLD, pos, "h141_%s_hold" % block)


def lev_by_stop(cfg, price, stop_dist):
    if not stop_dist or stop_dist != stop_dist or price <= 0:
        return 1.0
    return float(min(1.0, RISK / (stop_dist / price)))


def book(prep, a, mode, near, mid):
    n = len(prep["times"])
    ev, px = prep["ev"][a], prep["px"][a]
    cfg = live.asset_cfg(a, dict(prep["cfg"]))
    stop_pct = cfg["stop_units"] * cfg["barrier_atr"] * ev["atr1h"].values.astype(float) / px["close"]
    ok = np.isfinite(prep["odds"]["live"][a][:, 0])
    lo = max(int(np.argmax(ok)) if ok.any() else n, prep["birth_idx"], 1)
    CTX.clear()
    CTX.update(i=lo, far=mode in ("F2_far", "F23", "F123"), monthly=mode in ("F3_monthly", "F23", "F123", "F13"),
               stop_pct=stop_pct, near=near, blocked={"far": 0, "monthly": 0},
               blocked_h={"far": {"h1": 0, "h2": 0}, "monthly": {"h1": 0, "h2": 0}}, lo_mid=mid)
    policy.decide = wrapped
    if mode in ("F1_size", "F123", "F13"):
        backtest.leverage = lev_by_stop
    try:
        b, tr, lo2 = h137.book(prep, a, {}, 1.0)
    finally:
        policy.decide, backtest.leverage = _decide, _lev
    assert CTX["i"] == n
    return b, tr, lo2, dict(CTX["blocked"]), {k: dict(v) for k, v in CTX["blocked_h"].items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--monthly", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)  # noqa: E731
    t0 = time.time()
    prep = h120.prep_group("crypto", list(COINS), os.path.join(a.fits_dir, "crypto"), h126.END, log=say)
    times = prep["times"]
    n = len(times)
    mid = int(times.searchsorted(pd.Timestamp(h126.MID, tz="UTC")))
    hold = int(times.searchsorted(pd.Timestamp(h126.HOLD, tz="UTC")))
    near = {}
    for c in COINS:
        lv = month_levels(monthly_closes(a.monthly, c))
        near[c] = near_support(times, prep["px"][c]["close"], lv)
        bi = prep["birth_idx"]
        cur = lv.get(int(times[-1].year * 12 + times[-1].month), [])
        say("%s: sessions inside F3's band from birth %d of %d (%.1f%%); levels in the last month: %s" % (
            c, int(near[c][bi:].sum()), n - bi, 100 * near[c][bi:].mean(), [round(x) for x in cur]))
    res = {"end": h126.END, "variants": {}}
    for name in VARIANTS:
        cell, curves = {}, []
        for c in COINS:
            b, tr, lo, blk, blk_h = book(prep, c, name, near[c], mid)
            tr.to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (name, c)), index=False)
            cell[c] = {"all": h137.seg(b, tr, times, lo, lo, n), "h1": h137.seg(b, tr, times, lo, lo, mid),
                       "h2": h137.seg(b, tr, times, lo, mid, n), "holdout": h137.seg(b, tr, times, lo, hold, n),
                       "blocked": blk, "blocked_halves": blk_h}
            curves.append(pd.Series(b["equity"][lo:n], index=times[lo:n]))
            say("%s %s done (%.0fs)" % (name, c, time.time() - t0))
        eq = pd.concat(curves, axis=1).ffill().fillna(h137.START).sum(axis=1).values
        pooled = {s: {k: sum(cell[c][s][k] for c in COINS) for k in ("trades", "per_year", "sum_r", "net_usd")}
                  for s in ("all", "h1", "h2", "holdout")}
        pooled["worst_fall_pct"] = float(np.min(eq / np.maximum.accumulate(eq) - 1.0) * 100)
        pooled["blocked"] = {k: sum(cell[c]["blocked"][k] for c in COINS) for k in ("far", "monthly")}
        res["variants"][name] = {"coins": cell, "pooled": pooled}
    v0 = res["variants"]["V0_live"]["pooled"]
    verdict = {}
    for name, v in res["variants"].items():
        if name == "V0_live":
            continue
        p = v["pooled"]
        if name == "F13":
            verdict[name] = "descriptive (not registered)"
            continue
        if name in ("F1_size", "F123"):
            better = p["worst_fall_pct"] >= v0["worst_fall_pct"] + 5.0 and p["h1"]["net_usd"] > 0 and p["h2"]["net_usd"] > 0
        else:
            better = p["h1"]["sum_r"] > v0["h1"]["sum_r"] and p["h2"]["sum_r"] > v0["h2"]["sum_r"]
        word = "better" if better else "not better"
        if name == "F3_monthly" and p["blocked"]["monthly"] < 20:
            word = "too few cases to judge"
        verdict[name] = word
    res["verdict"] = verdict
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    for name, v in res["variants"].items():
        p = v["pooled"]
        say("%-11s %-22s | all %4d (%.0f/yr) %+.1fR $%+.0f | h1 %+.1fR $%+.0f h2 %+.1fR $%+.0f hold %+.1fR $%+.0f | "
            "fall %.1f%% | blocked far %d monthly %d | BTC %+.1fR $%+.0f ETH %+.1fR $%+.0f" % (
                name, verdict.get(name, "-"), p["all"]["trades"], p["all"]["per_year"], p["all"]["sum_r"],
                p["all"]["net_usd"], p["h1"]["sum_r"], p["h1"]["net_usd"], p["h2"]["sum_r"], p["h2"]["net_usd"],
                p["holdout"]["sum_r"], p["holdout"]["net_usd"], p["worst_fall_pct"], p["blocked"]["far"],
                p["blocked"]["monthly"], v["coins"]["BTCUSDT"]["all"]["sum_r"], v["coins"]["BTCUSDT"]["all"]["net_usd"],
                v["coins"]["ETHUSDT"]["all"]["sum_r"], v["coins"]["ETHUSDT"]["all"]["net_usd"]))
    say("VERDICT %s" % json.dumps(verdict))


if __name__ == "__main__":
    main()
