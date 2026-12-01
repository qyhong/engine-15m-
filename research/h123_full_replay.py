# -*- coding: utf-8 -*-
"""H123, FULL REPLAY (registered 1 Dec 2026, 06:18 UTC, before this ran): the trail Setups book on BTC and ETH as it is, and
with `stop_ema10` (the stop never inside the daily EMA10, the same money at risk, the trail armed at the original distance).
Research only: reads the evidence store and a COPY of the cached fits; the engine's own shadows.run; changes nothing.

    python research/h123_full_replay.py --fits-dir <folder with crypto/> --out <folder>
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

import h120_forced_and_cap as h120  # noqa: E402
from engine15 import data, labels, shadows  # noqa: E402

END = "2026-11-30 23:45"
BASE = {"trail": True, "early": True}
BOOKS = (("base", BASE), ("ema10", dict(BASE, stop_ema10=True)))
SEGS = ("all", "h1", "h2", "holdout")
ASSETS = ["BTCUSDT", "ETHUSDT"]
BAR_MS, DAY_MS = 900000, 86400000


def daily_ema10(tms, close):
    """Per 15-minute session k: the EMA10 (span 10) of the daily closes of the UTC days closed by session k's close."""
    day = tms // DAY_MS
    last = np.append(np.nonzero(np.diff(day))[0], len(day) - 1)          # the last session of each stored day
    v, e = close[last], np.full(len(last), np.nan)                        # as h123_stop_ema10.load: seeded with the first 10 days' mean
    if len(v) >= 10:
        e[9] = v[:10].mean()
        for j in range(10, len(v)):
            e[j] = v[j] * 2 / 11 + e[j - 1] * 9 / 11
    end = (day[last] + 1) * DAY_MS                                        # when that day closes
    i = np.searchsorted(end, tms + BAR_MS, side="right") - 1             # the last day closed by this session's close
    return np.where(i >= 0, e[np.maximum(i, 0)], np.nan)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    h120.CAPS = (("live", 0.40),)
    assert dict(shadows.CHALLENGERS["b_trail_setups"]["rule"]) == BASE
    prep = h120.prep_group("crypto", ASSETS, os.path.join(a.fits_dir, "crypto"), END, log=say)
    times, tms, n = prep["times"], data.to_ms(prep["times"]), len(prep["times"])
    tms = np.asarray(tms, dtype=np.int64)
    res, curves, eqs = {"end": str(times[-1])[:16], "markets": {}}, {}, dict((b, {}) for b, _r in BOOKS)
    t0 = time.time()
    for m in ASSETS:
        ok = np.isfinite(prep["odds"]["live"][m][:, 0])
        lo = max(int(np.argmax(ok)) if ok.any() else n, prep["birth_idx"], 1)
        aux = shadows.aux_from_ev(prep["ev"][m], prep["px"][m])
        aux["stop_ema10"] = daily_ema10(tms, prep["px"][m]["close"])
        tgt = aux["targets"]
        row_of = lambda k, tgt=tgt: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float)   # noqa: E731
        cut = dict((k, min(max(int(times.searchsorted(pd.Timestamp(d, tz="UTC"))), lo + 1), n - 1))
                   for k, d in (("mid", "2023-06-08"), ("hold", "2025-11-11")))
        span = {"all": (lo, n), "h1": (lo, cut["mid"]), "h2": (cut["mid"], n), "holdout": (cut["hold"], n)}
        inp = shadows.book_inputs(dict(prep, odds=prep["odds"]["live"]), m)
        out = {"window": [str(times[lo])[:16], str(times[n - 1])[:16]]}
        for name, rule in BOOKS:
            b = shadows.run(inp["px"], inp["odds"], inp["shock"], inp["tide"], inp["unit"],
                            shadows.asset_cfg(m, dict(prep["cfg"])), lo, n, bias=inp["bias"], guard=inp["guard"],
                            rule=dict(rule), aux=aux, times_ms=tms, row_of=row_of)
            out[name] = dict((s, h120.seg(b, *span[s])) for s in SEGS)
            tr = b["trades"].copy()
            e = aux["stop_ema10"][np.maximum(tr["i_in"].values - 1, 0)]   # the level known when the entry was decided
            out[name]["stop_is_the_level_pct"] = float((np.abs(tr["stop0"].values - e) < 1e-9 * tr["p_in"].values).mean() * 100)
            out[name]["stop_dist_median_pct"] = float((np.abs(tr["stop0"] / tr["p_in"] - 1) * 100).median())
            tr["year"] = pd.to_datetime(tr["t_in_ms"], unit="ms").dt.year
            g = tr.groupby("year")["r_mult"]
            out[name]["by_year"] = dict((int(y), [int(c), float(s)]) for y, c, s in zip(g.count().index, g.count(), g.sum()))
            tr.to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (m, name)), index=False)
            eqs[name][m] = pd.Series(b["equity"][lo:n], index=times[lo:n])
            say("%s %s: %d trades, %.1fR (%.0fs)" % (m, name, len(tr), tr["r_mult"].sum(), time.time() - t0))
        res["markets"][m] = out
    pool = {}
    for name, _r in BOOKS:
        c = {}
        for s in SEGS:
            xs = [res["markets"][m][name][s] for m in ASSETS]
            t, r = sum(x["trades"] for x in xs), sum(x["sum_r"] for x in xs)
            c[s] = {"trades": t, "sum_r": r, "mean_r": r / t if t else None,
                    "won": sum((x["won"] or 0) * x["trades"] for x in xs) / t if t else None, "net": sum(x["net"] for x in xs)}
        eq = pd.concat([eqs[name][m] for m in ASSETS], axis=1).ffill().fillna(shadows.START_EQUITY).sum(axis=1)
        c["worst_fall"] = h120.fall(eq.values)
        pool[name] = c
    res["pooled"] = pool
    B, V = pool["base"], pool["ema10"]
    chk = {}
    for s in ("h1", "h2"):
        chk["sum_" + s] = bool(V[s]["sum_r"] >= B[s]["sum_r"])
        chk["mean_" + s] = bool(V[s]["mean_r"] >= B[s]["mean_r"])
    chk["worst_fall"] = bool(V["worst_fall"] >= 1.10 * B["worst_fall"])       # both are negative percentages
    res["bar"] = chk
    res["verdict"] = "not worse than today's stop" if all(chk.values()) else "not shown to be better"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    for name in ("base", "ema10"):
        for s in SEGS:
            x = pool[name][s]
            say("%-6s %-8s %5d trades  %8.1fR  %7.4fR a trade  won %.1f%%  net %.0f" % (
                name, s, x["trades"], x["sum_r"], x["mean_r"] or 0, x["won"] or 0, x["net"]))
        say("%-6s worst fall %.1f%%" % (name, pool[name]["worst_fall"]))
    say("%s %s" % (res["verdict"], chk))


if __name__ == "__main__":
    main()
