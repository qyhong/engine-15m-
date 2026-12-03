# -*- coding: utf-8 -*-
"""H135 (registered 3 Dec 2026, 10:10 UTC, before this file): the long rules for the VIP members on BTC and ETH, side by
side in their own R. A-F come from H133's trail-book setups (live and centred Lead); G is the owner's near-low long (the
vault's rule of 3 Dec) simulated on the engine's Binance 15-minute bars. Research only; changes nothing.

    python research/h135_long_rules.py --bars <folder with btcusdt_15m.csv, ethusdt_15m.csv> --out <folder>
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

COINS = ("BTCUSDT", "ETHUSDT")
BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}
H133 = os.path.join(ROOT, "research", "out", "h133_centred_prior")
START = "2020-02-05"
GRID = tuple(float(b) for b in range(0, 9))
COST = 0.0010
ZONE, STOP_K, ARM, ATR_K, ATR_N = 1.05, 0.882, 1.05, 2.0, 14
MID_MS, HOLD_MS, END_MS, START_MS = (pd.Timestamp(d, tz="UTC").value // 10 ** 6
                                     for d in (h126.MID, h126.HOLD, h126.END, START))
YEARS = (END_MS - START_MS) / (365.25 * 86400e3)


def setups(variant):
    out = []
    for c in COINS:
        t = pd.read_csv(os.path.join(H133, "trades_%s_%s.csv" % (variant, c)))
        t["coin"] = c
        out.append(t[t.side == 1])
    return pd.concat(out, ignore_index=True)


def stats(x, years=YEARS, lo_ms=None):
    """Summed R, R a year, setups a year, share won, worst fall, halves, holdout, each coin."""
    if lo_ms is not None:
        x = x[x.t_in_ms >= lo_ms]
    out = {"n": int(len(x)), "sum_r": float(x.r_mult.sum()), "r_per_year": float(x.r_mult.sum() / years),
           "per_year": float(len(x) / years), "won_pct": float((x.r_mult > 0).mean() * 100) if len(x) else None,
           "mean_r": float(x.r_mult.mean()) if len(x) else None,
           "worst_fall_r": h126.fall_r(x.t_out_ms.values, x.r_mult.values)}
    for k, sel in (("h1", x.t_in_ms < MID_MS), ("h2", x.t_in_ms >= MID_MS), ("holdout", x.t_in_ms >= HOLD_MS)):
        y = x[sel]
        out[k] = {"n": int(len(y)), "sum_r": float(y.r_mult.sum())}
    for c in COINS:
        y = x[x.coin == c]
        out[c] = {"n": int(len(y)), "sum_r": float(y.r_mult.sum()),
                  "h1": float(y[y.t_in_ms < MID_MS].r_mult.sum()), "h2": float(y[y.t_in_ms >= MID_MS].r_mult.sum())}
    return out


def walk_bar(L):
    """E / F: per coin, the long-only bar with the most first-half R (ties: the lower), and its trades from then on."""
    picks, keep = {}, []
    for c in COINS:
        y = L[(L.coin == c) & (L.t_in_ms < MID_MS)]
        best = max(GRID, key=lambda b: (round(float(y[y.lead_dir >= b].r_mult.sum()), 9), -b))
        picks[c] = best
        keep.append(L[(L.coin == c) & (L.lead_dir >= best)])
    return picks, pd.concat(keep, ignore_index=True)


def near_low(bars, coin):
    """G on one coin: the trades as rows (t_in_ms, t_out_ms, side, p_in, p_out, stop0, r_mult, why_out, coin)."""
    df = pd.read_csv(bars).sort_values("ts_ms").drop_duplicates("ts_ms")
    df = df[df.ts_ms <= END_MS].reset_index(drop=True)
    t = pd.to_datetime(df.ts_ms, unit="ms", utc=True)
    s = df.set_index(t)
    L = s["low"].rolling("365D").min().values
    o, h, lo, c = (df[k].values.astype(float) for k in ("open", "high", "low", "close"))
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum.reduce([h - lo, np.abs(h - pc), np.abs(lo - pc)])
    atr = pd.Series(tr).ewm(alpha=1.0 / ATR_N, adjust=False).mean().values
    ts = df.ts_ms.values
    first = int(np.searchsorted(ts, START_MS))
    rows, pos, can = [], None, True
    n = len(df)
    for i in range(first, n):
        if pos is not None and i > pos["i"]:
            if o[i] <= pos["stop"]:
                ex, why = o[i], "STOP_GAP"
            elif lo[i] <= pos["stop"]:
                ex, why = pos["stop"], ("TRAIL" if pos["armed"] else "STOP")
            else:
                ex = None
            if ex is not None:
                rows.append(_row(pos, ts[i], ex, why, coin))
                pos = None
        if pos is not None and i >= pos["i"]:
            if i == pos["i"] and lo[i] <= pos["stop"]:          # the entry bar itself traded through the stop
                rows.append(_row(pos, ts[i], pos["stop"] if o[i] > pos["stop"] else o[i], "STOP", coin))
                pos = None
            else:
                if not pos["armed"] and c[i] >= ARM * pos["entry"]:
                    pos["armed"] = True
                if pos["armed"]:
                    pos["stop"] = max(pos["stop"], c[i] - ATR_K * atr[i])
        if c[i] > ZONE * L[i]:
            can = True
        if pos is None and can and c[i] <= ZONE * L[i] and i + 1 < n:
            pos = {"i": i + 1, "t_in": int(ts[i + 1]), "entry": float(o[i + 1]), "stop": float(STOP_K * L[i]),
                   "stop0": float(STOP_K * L[i]), "armed": False}
            can = False
    if pos is not None:                                          # still open at the end: marked at the last close
        rows.append(_row(pos, ts[n - 1], c[n - 1], "OPEN_AT_END", coin))
    return pd.DataFrame(rows)


def _row(pos, t_out, ex, why, coin):
    e, s0 = pos["entry"], pos["stop0"]
    r = ((ex - e) - COST * (e + ex)) / (e - s0) if e > s0 else np.nan
    return {"t_in_ms": pos["t_in"], "t_out_ms": int(t_out), "side": 1, "p_in": e, "p_out": float(ex), "stop0": s0,
            "r_mult": float(r), "why_out": why, "coin": coin}


def held(x):
    """Merged [in, out] intervals of a set of trades, per coin."""
    out = {}
    for c in COINS:
        iv = sorted(zip(x[x.coin == c].t_in_ms, x[x.coin == c].t_out_ms))
        m = []
        for a, b in iv:
            if m and a <= m[-1][1]:
                m[-1][1] = max(m[-1][1], b)
            else:
                m.append([a, b])
        out[c] = m
    return out


def overlap_pct(g, other):
    """The share of G's time in a position during which `other` is also long on that coin."""
    hg, ho = held(g), held(other)
    tot = both = 0
    for c in COINS:
        for a, b in hg[c]:
            tot += b - a
            for x, y in ho[c]:
                both += max(0, min(b, y) - max(a, x))
    return float(both / tot * 100) if tot else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    live, cen = setups("live"), setups("centred")
    join = lambda L: pd.concat([L[(L.coin == c) & (L.lead_dir >= b)] for c, b in BARS.items()], ignore_index=True)  # noqa
    pe, E = walk_bar(live)
    pf, F = walk_bar(cen)
    G = pd.concat([near_low(os.path.join(a.bars, "%s_15m.csv" % c.lower()), c) for c in COINS], ignore_index=True)
    G.to_csv(os.path.join(a.out, "trades_G_near_low.csv"), index=False)
    h2y = (END_MS - MID_MS) / (365.25 * 86400e3)
    cands = {"A_today_live_bars": stats(join(live)), "B_8dec_centred_bars": stats(join(cen)),
             "C_live_every_long": stats(live), "D_centred_every_long": stats(cen),
             "E_live_walk_bar": dict(stats(E, h2y, MID_MS), picks=pe, whole_span=stats(E)),
             "F_centred_walk_bar": dict(stats(F, h2y, MID_MS), picks=pf, whole_span=stats(F)),
             "G_near_low": stats(G)}
    holds = {}
    for k, v in cands.items():
        holds[k] = bool(v["h2"]["sum_r"] > 0) if k[0] in "EF" else bool(v["h1"]["sum_r"] > 0 and v["h2"]["sum_r"] > 0)
    ok = [k for k in cands if holds[k]]
    best = max(ok, key=lambda k: (cands[k]["r_per_year"], cands[k]["worst_fall_r"])) if ok else None
    res = {"end": h126.END, "candidates": cands, "holds": holds, "best": best,
           "verdict": best or "no long rule shown to hold",
           "G_overlap_pct": {"with_A": overlap_pct(G, join(live)), "with_B": overlap_pct(G, join(cen))},
           "G_exits": G.why_out.value_counts().to_dict(),
           "H107_quoted": "rule A NO PASS: 123 trades, -0.7R (first half -10.6R, second +9.8R)"}
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    for k, v in cands.items():
        say("%-22s holds %-5s | %4d setups (%.0f/yr) %+.1fR (%+.2fR/yr) won %.0f%% fall %.1fR | h1 %+.1fR h2 %+.1fR "
            "holdout %+.1fR (%d) | BTC %+.1fR (h1 %+.1f h2 %+.1f) ETH %+.1fR (h1 %+.1f h2 %+.1f)%s" % (
                k, holds[k], v["n"], v["per_year"], v["sum_r"], v["r_per_year"], v["won_pct"] or 0, v["worst_fall_r"],
                v["h1"]["sum_r"], v["h2"]["sum_r"], v["holdout"]["sum_r"], v["holdout"]["n"],
                v["BTCUSDT"]["sum_r"], v["BTCUSDT"]["h1"], v["BTCUSDT"]["h2"], v["ETHUSDT"]["sum_r"],
                v["ETHUSDT"]["h1"], v["ETHUSDT"]["h2"], (" picks %s" % v["picks"]) if "picks" in v else ""))
    say("G overlap with A/B: %s | G exits %s" % (res["G_overlap_pct"], res["G_exits"]))
    say("BEST: %s" % res["verdict"])


if __name__ == "__main__":
    main()
