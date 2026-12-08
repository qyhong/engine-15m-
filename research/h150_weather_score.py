# -*- coding: utf-8 -*-
"""H150 (registered 8 Dec 2026, 11:44 UTC, before this file): the "weather score" of the centred Lead on BTC and ETH.
Every strong call (|centred Lead| >= 5 points) from the first session with odds to 2026-11-30 23:45, H133's 24-hour
grade: up calls and down calls beside the usual share of up and down, two parrots on the same rows ("always down",
"follow the last 30 days"), the Lead shifted to the wrong dates (H80's design, 10,000 draws), rising against falling
calendar years. Five pass points fixed in research/HYPOTHESES.md. The Lead is H133's own code (h133.load_group,
leanprep.walk_forward_cached, h133.centred_probs, h133.odds_of); nothing of it is re-implemented here. Research only.

    python research/h150_weather_score.py --fits-dir <empty or cached folder> --out <folder>
    python research/h150_weather_score.py --from-npz <folder>/lead.npz --out <folder>     (score again, no refits)
"""
import argparse
import gc
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

ASSETS = ["BTCUSDT", "ETHUSDT"]
BAR = 0.05                       # a strong call: |Lead| >= 5 points (h132.EDGE_BAR)
UP, DOWN = 1, 2                  # labels.UP, labels.DOWN (checked against the engine in build())
MID, HOLD, END = "2023-06-08", "2025-11-11", "2026-11-30 23:45"      # h126.MID, HOLD, END (checked in build())
D30 = 30 * 96                    # 2,880 sessions
MARGIN = 7 * 96                  # H80's 7-day margin
SEED = 20261208150
EXPECT = {"h1": (53.91, 26776), "h2": (55.90, 19385), "holdout": (51.90, 4638), "all": (54.75, 46161)}   # H133, centred


def ms(d):
    return int(pd.Timestamp(d, tz="UTC").value // 10 ** 6)


def year_labels(times_ms, close, end_ms):
    """{year: (rising?, this year's last close, the close it is compared with, note)} for one coin's stored bars:
    rising when the year's last close (to end_ms) is above the last close of the year before."""
    keep = times_ms <= end_ms
    t, c = times_ms[keep], close[keep]
    ok = np.isfinite(c)
    t, c = t[ok], c[ok]
    yr = pd.to_datetime(t, unit="ms", utc=True).year.values
    out, prev = {}, None
    for Y in sorted(set(yr.tolist())):
        z = c[yr == Y]
        if prev is None:
            ref, note = float(z[0]), "no bar of the year before: against the year's first stored close"
        else:
            ref, note = prev, ""
        out[int(Y)] = (bool(z[-1] > ref), float(z[-1]), ref, note)
        prev = float(z[-1])
    return out


def rows_of(D, lo):
    """One coin's arrays -> its rows from lo: graded (up or down, grade known in the span, Lead finite), the strong
    calls, the 30-day parrot."""
    edge, y, res, close = D["edge"], D["y"], D["res"], D["close"]
    n = len(edge)
    k = np.arange(n)
    graded = (k >= lo) & np.isfinite(edge) & (y > 0) & (k + res < n)
    strong = graded & (np.abs(edge) >= BAR)
    past = np.full(n, np.nan)
    past[D30:] = close[:-D30]
    p30_up = close > past                                    # False (down) when the earlier bar is missing
    return {"graded": graded, "strong": strong, "is_up": y == UP, "call_up": edge > 0, "p30_up": p30_up}


def cell(R, sel):
    """The read-out of one cell: R = pooled row arrays, sel = the cell's rows."""
    base = R["graded"] & sel
    S = R["strong"] & sel
    up, cu, p30 = R["is_up"], R["call_up"], R["p30_up"]
    out = {"graded_rows": int(base.sum()), "strong_calls": int(S.sum())}
    share = lambda m, hit: (float(hit[m].mean() * 100) if m.any() else None)        # noqa: E731
    out["usual_up_pct"] = share(base, up)
    out["usual_down_pct"] = share(base, ~up)
    upc, dnc = S & cu, S & ~cu
    out["up_calls"], out["down_calls"] = int(upc.sum()), int(dnc.sum())
    out["up_calls_right_pct"] = share(upc, up)
    out["down_calls_right_pct"] = share(dnc, ~up)
    out["lead_hit_pct"] = share(S, cu == up)
    out["always_down_hit_pct"] = share(S, ~up)
    out["follow_30d_hit_pct"] = share(S, p30 == up)
    out["up_share_on_strong_rows_pct"] = share(S, up)
    out["follow_30d_says_up_pct"] = share(S, p30)
    dis = S & (cu != p30)
    out["disagree_rows"] = int(dis.sum())
    out["lead_right_when_disagree_pct"] = share(dis, cu == up)
    parrots = [x for x in (out["always_down_hit_pct"], out["follow_30d_hit_pct"]) if x is not None]
    out["better_parrot_pct"] = max(parrots) if parrots else None
    if parrots:
        out["better_parrot"] = "always down" if out["always_down_hit_pct"] >= out["follow_30d_hit_pct"] else "follow 30 days"
    p1 = (out["up_calls"] > 0 and out["down_calls"] > 0 and out["up_calls_right_pct"] > out["usual_up_pct"]
          and out["down_calls_right_pct"] > out["usual_down_pct"])
    p2 = out["strong_calls"] > 0 and out["lead_hit_pct"] > out["better_parrot_pct"]
    p3 = out["disagree_rows"] > 0 and out["lead_right_when_disagree_pct"] > 50.0
    out["point1"], out["point2"], out["point3"] = bool(p1), bool(p2), bool(p3)
    return out


def date_shift(coins, L, n, mid_idx, draws, seed=SEED, say=None):
    """H80's circular time shift of each coin's Lead over the common window [L, n), one delta per draw for both coins.
    coins: [{edge, y, res}]. -> real and drawn hit rates for all / h1 / h2 and the p-values."""
    W = n - L
    room = W - 2 * D30 - MARGIN
    if room <= 0:
        raise RuntimeError("window of %d sessions is too short for a 30-day shift" % W)
    m = max(0, min(W, mid_idx - L))
    C, Gd = [], []
    for D in coins:
        e = D["edge"][L:n]
        c = np.zeros(W, np.int8)
        fin = np.isfinite(e)
        c[fin & (e >= BAR)] = 1
        c[fin & (e <= -BAR)] = -1
        k = np.arange(L, n)
        known = (D["y"][L:n] > 0) & (k + D["res"][L:n] < n)
        g = np.zeros(W, np.int8)
        g[known & (D["y"][L:n] == UP)] = 1
        g[known & (D["y"][L:n] == DOWN)] = -1
        C.append(c)
        Gd.append(g)

    def stat(delta):
        h = np.zeros(3, np.int64)
        q = np.zeros(3, np.int64)
        for c, g in zip(C, Gd):
            p = (np.roll(c, delta) if delta else c) * g
            hit, call = p > 0, p != 0
            h1h, h1c = int(hit[:m].sum()), int(call[:m].sum())
            ah, ac = int(hit.sum()), int(call.sum())
            h += (ah, h1h, ah - h1h)
            q += (ac, h1c, ac - h1c)
        return h, q

    rh, rq = stat(0)
    real = [float(rh[i] / rq[i] * 100) if rq[i] else None for i in range(3)]
    sims = np.full((draws, 3), np.nan)
    deltas = np.zeros(draws, np.int64)
    t0 = time.time()
    for d in range(draws):
        u = np.random.default_rng([seed, d]).random()
        delta = D30 + int(np.floor(u * room))
        deltas[d] = delta
        h, q = stat(delta)
        ok = q > 0
        sims[d, ok] = h[ok] / q[ok] * 100
        if say and (d + 1) % 2000 == 0:
            say("   date shift: %d of %d draws (%.0fs)" % (d + 1, draws, time.time() - t0))
    out = {"window_sessions": int(W), "draws": int(draws), "seed": int(seed), "delta_min": int(deltas.min()),
           "delta_max": int(deltas.max()), "min_distance_sessions": int(min(deltas.min(), W - deltas.max())), "cells": {}}
    for i, name in enumerate(("all", "h1", "h2")):
        s = sims[:, i]
        fin = np.isfinite(s)
        if real[i] is None:
            out["cells"][name] = {"real_hit_pct": None, "calls": 0, "p": None}
            continue
        ge = int((s[fin] >= real[i]).sum())
        le = int((s[fin] <= real[i]).sum())
        out["cells"][name] = {"real_hit_pct": real[i], "calls": int(rq[i]), "p": (1 + ge) / (1 + draws),
                              "p_lower_tail": (1 + le) / (1 + draws), "draws_without_calls": int((~fin).sum()),
                              "shifted_mean_pct": float(np.nanmean(s)) if fin.any() else None,
                              "shifted_p05_p50_p95_p99": [float(x) for x in np.nanpercentile(s, [5, 50, 95, 99])] if fin.any() else None,
                              "shifted_max_pct": float(np.nanmax(s)) if fin.any() else None}
    return out


def score(data, draws, end=END, say=None):
    """data: {coin: {edge, y, res, close, tms, lo, all_tms, all_close}} -> the whole H150 result."""
    mid_ms, hold_ms, end_ms = ms(MID), ms(HOLD), ms(end)
    parts, labs = [], {}
    for a in ASSETS:
        D = data[a]
        r = rows_of(D, int(D["lo"]))
        yl = year_labels(np.asarray(D["all_tms"]), np.asarray(D["all_close"], dtype=float), end_ms)
        labs[a] = dict((str(Y), {"rising": v[0], "last_close": v[1], "against": v[2], "note": v[3]}) for Y, v in yl.items())
        yr = pd.to_datetime(D["tms"], unit="ms", utc=True).year.values
        r["t"] = np.asarray(D["tms"], dtype=np.int64)
        r["year"] = yr
        r["rising"] = np.array([yl[int(Y)][0] for Y in yr], dtype=bool)
        r["coin"] = np.full(len(yr), ASSETS.index(a))
        parts.append(r)
    R = dict((k, np.concatenate([p[k] for p in parts])) for k in parts[0])
    every = np.ones(len(R["t"]), bool)
    cells = {"all": cell(R, every), "h1": cell(R, R["t"] < mid_ms), "h2": cell(R, R["t"] >= mid_ms),
             "holdout": cell(R, R["t"] >= hold_ms), "rising_years": cell(R, R["rising"]),
             "falling_years": cell(R, ~R["rising"])}
    years = dict((str(int(Y)), cell(R, R["year"] == Y)) for Y in sorted(set(R["year"][R["graded"]].tolist())))
    coins = {}
    for i, a in enumerate(ASSETS):
        coins[a] = dict((k, cell(R, (R["coin"] == i) & sel)) for k, sel in
                        (("all", every), ("h1", R["t"] < mid_ms), ("h2", R["t"] >= mid_ms)))
    n = len(data[ASSETS[0]]["edge"])
    L = max(int(data[a]["lo"]) for a in ASSETS)
    mid_idx = int(np.searchsorted(np.asarray(data[ASSETS[0]]["tms"], dtype=np.int64), mid_ms))
    shift = date_shift([data[a] for a in ASSETS], L, n, mid_idx, draws, say=say)
    sc = shift["cells"]
    pv = lambda k: sc[k]["p"]                                                     # noqa: E731
    points = {
        "1_up_and_down_calls_beat_usual_share_both_halves": bool(cells["h1"]["point1"] and cells["h2"]["point1"]),
        "2_lead_beats_better_parrot_both_halves": bool(cells["h1"]["point2"] and cells["h2"]["point2"]),
        "3_lead_right_over_half_when_disagreeing_with_30d_both_halves": bool(cells["h1"]["point3"] and cells["h2"]["point3"]),
        "4_date_shift_p_all_0.01_halves_0.10": bool(pv("all") is not None and pv("h1") is not None and pv("h2") is not None
                                                    and pv("all") <= 0.01 and pv("h1") <= 0.10 and pv("h2") <= 0.10),
        "5_points_1_and_2_on_rising_and_on_falling_years": bool(
            cells["rising_years"]["point1"] and cells["rising_years"]["point2"]
            and cells["falling_years"]["point1"] and cells["falling_years"]["point2"]),
    }
    return {"hypothesis": "H150", "end": end, "bar_pts": BAR * 100, "mid": MID, "holdout_from": HOLD, "cells": cells,
            "years": years, "coins": coins, "year_labels": labs, "date_shift": shift, "points": points,
            "verdict": "not luck on history" if all(points.values()) else "luck, or not shown"}


def build(fits_dir, end, say):
    """The centred Lead of BTC and ETH by H133's own code path -> the arrays score() reads."""
    import h126_bounce_add as h126
    import h132_learned_spread as h132
    import h133_centred_prior as h133
    from engine15 import data as edata, labels, leanprep
    assert (labels.UP, labels.DOWN) == (UP, DOWN) and h132.EDGE_BAR == BAR
    assert (h126.MID, h126.HOLD, h126.END) == (MID, HOLD, END)
    t0 = time.time()
    G = h133.load_group("crypto", ASSETS, end)
    n = G["n"]
    tms = np.asarray(edata.to_ms(G["times"]), dtype=np.int64)
    probs, models, frep = leanprep.walk_forward_cached(G["X"], G["ready"], G["y"], G["cfg"], G["birth_idx"], G["floor"],
                                                       n, os.path.join(fits_dir, "crypto"))
    say("crypto: %d sessions; %d refits, %d from the cache (%.0fs)" % (n, frep["refits"], frep["reused"], time.time() - t0))
    del probs
    gc.collect()
    probs, _shift = h133.centred_probs(G, models)
    odds, stats = h133.odds_of(G, probs)
    del probs, models
    gc.collect()
    out, rep = {}, {}
    mid_ms, hold_ms = ms(MID), ms(HOLD)
    for a in ASSETS:
        o = odds[a]
        ok = np.isfinite(o[:, 0])
        lo = max(int(np.argmax(ok)) if ok.any() else n, G["birth_idx"], 1)            # h130.book's start row (H133)
        rep[a] = h132.hits(o, G["y"][a], G["res"][a], tms, lo, n, (mid_ms, hold_ms))
        bars = edata.load(a)
        out[a] = {"edge": o[:, labels.UP] - o[:, labels.DOWN], "y": np.asarray(G["y"][a]), "res": np.asarray(G["res"][a]),
                  "close": G["px"][a]["close"], "tms": tms, "lo": lo,
                  "all_tms": np.asarray(edata.to_ms(bars.index), dtype=np.int64),
                  "all_close": bars["close"].values.astype(float)}
    pooled = dict((k, [sum(rep[a][k][0] for a in ASSETS), sum(rep[a][k][1] for a in ASSETS)]) for k in ("all", "h1", "h2", "holdout"))
    h133_hits = dict((k, {"calls": c, "hit_pct": (h / c * 100) if c else None}) for k, (h, c) in pooled.items())
    say("H133's strong-call hit rates here: %s" % " ".join("%s %.2f%% (%d)" % (k, v["hit_pct"] or 0, v["calls"])
                                                           for k, v in h133_hits.items()))
    return out, {"h133_hits": h133_hits, "lead_stats": stats, "refits": frep["refits"], "reused": frep["reused"]}


def reproduces(h133_hits):
    return all(h133_hits[k]["calls"] == c and h133_hits[k]["hit_pct"] is not None and abs(h133_hits[k]["hit_pct"] - p) < 0.006
               for k, (p, c) in EXPECT.items())


def fmt(x, nd=2):
    return "none" if x is None else ("%." + str(nd) + "f") % x


def report(res):
    c, s, p = res["cells"], res["date_shift"]["cells"], res["points"]
    word = lambda b: "PASS" if b else "FAIL"                                     # noqa: E731
    L = ["# H150. Weather score of the centred Lead on BTC and ETH (on history)", "",
         "**Verdict: \"%s\".** On history only; nothing here is a proven edge. History was looked at many times and the "
         "last year was already read by H133." % res["verdict"], "",
         "Strong calls (|Lead| >= 5 points), 24-hour grade, both coins pooled, to %s. Halves split at %s." % (res["end"], res["mid"]), "",
         "## The five points", ""]
    names = list(p)
    L.append("1. %s. Up and down calls against the usual share, both halves." % word(p[names[0]]))
    for h in ("h1", "h2"):
        x = c[h]
        L.append("   - %s: up calls right %s%% (%d) against usual up %s%%; down calls right %s%% (%d) against usual down %s%%: %s"
                 % (h, fmt(x["up_calls_right_pct"]), x["up_calls"], fmt(x["usual_up_pct"]), fmt(x["down_calls_right_pct"]),
                    x["down_calls"], fmt(x["usual_down_pct"]), word(x["point1"])))
    L.append("2. %s. The Lead against the better parrot on the same rows, both halves." % word(p[names[1]]))
    for h in ("h1", "h2"):
        x = c[h]
        L.append("   - %s: Lead %s%% (%d); always down %s%%; follow 30 days %s%%: %s"
                 % (h, fmt(x["lead_hit_pct"]), x["strong_calls"], fmt(x["always_down_hit_pct"]), fmt(x["follow_30d_hit_pct"]),
                    word(x["point2"])))
    L.append("3. %s. Where the Lead disagrees with the 30-day parrot, both halves." % word(p[names[2]]))
    for h in ("h1", "h2"):
        x = c[h]
        L.append("   - %s: Lead right %s%% of %d disagreeing rows: %s" % (h, fmt(x["lead_right_when_disagree_pct"]),
                                                                           x["disagree_rows"], word(x["point3"])))
    L.append("4. %s. Against the Lead shifted to the wrong dates (%d draws; needs p <= 0.01 overall, <= 0.10 each half)."
             % (word(p[names[3]]), res["date_shift"]["draws"]))
    for h in ("all", "h1", "h2"):
        x = s[h]
        L.append("   - %s: real %s%%; shifted mean %s%%, 95th percentile %s%%, best %s%%; p = %s"
                 % (h, fmt(x["real_hit_pct"]), fmt(x.get("shifted_mean_pct")),
                    fmt((x.get("shifted_p05_p50_p95_p99") or [None] * 4)[2]), fmt(x.get("shifted_max_pct")), fmt(x["p"], 4)))
    L.append("5. %s. Points 1 and 2 on rising years pooled and on falling years pooled." % word(p[names[4]]))
    for h in ("rising_years", "falling_years"):
        x = c[h]
        L.append("   - %s: up calls %s%% (%d) against usual up %s%%; down calls %s%% (%d) against usual down %s%%: point 1 %s. "
                 "Lead %s%%; always down %s%%; follow 30 days %s%%: point 2 %s"
                 % (h.replace("_", " "), fmt(x["up_calls_right_pct"]), x["up_calls"], fmt(x["usual_up_pct"]),
                    fmt(x["down_calls_right_pct"]), x["down_calls"], fmt(x["usual_down_pct"]), word(x["point1"]),
                    fmt(x["lead_hit_pct"]), fmt(x["always_down_hit_pct"]), fmt(x["follow_30d_hit_pct"]), word(x["point2"])))
    L += ["", "## Every cell", "",
          "| cell | strong calls | up calls right | usual up | down calls right | usual down | Lead | always down | follow 30d | disagree rows | Lead right there |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    rows = [(k, c[k]) for k in ("all", "h1", "h2", "holdout", "rising_years", "falling_years")]
    rows += [(k, v) for k, v in res["years"].items()]
    rows += [("%s %s" % (a, k), v) for a, d in res["coins"].items() for k, v in d.items()]
    for k, x in rows:
        L.append("| %s | %d | %s%% (%d) | %s%% | %s%% (%d) | %s%% | %s%% | %s%% | %s%% | %d | %s%% |"
                 % (k.replace("_", " "), x["strong_calls"], fmt(x["up_calls_right_pct"]), x["up_calls"], fmt(x["usual_up_pct"]),
                    fmt(x["down_calls_right_pct"]), x["down_calls"], fmt(x["usual_down_pct"]), fmt(x["lead_hit_pct"]),
                    fmt(x["always_down_hit_pct"]), fmt(x["follow_30d_hit_pct"]), x["disagree_rows"],
                    fmt(x["lead_right_when_disagree_pct"])))
    L += ["", "Holdout, single years and single coins are description only.", "", "## Rising and falling years", ""]
    for a, d in res["year_labels"].items():
        L.append("- %s: %s" % (a, ", ".join("%s %s%s" % (Y, "rising" if v["rising"] else "falling", " (*)" if v["note"] else "")
                                           for Y, v in d.items())))
    if any(v["note"] for d in res["year_labels"].values() for v in d.values()):
        L.append("- (*) no stored bar of the year before: that year is read against its own first stored close.")
    if "h133_hits" in res:
        L += ["", "## Check", "", "H133's pooled strong-call hit rates recomputed here: %s. Reproduces H133: %s."
              % (", ".join("%s %s%% (%d)" % (k, fmt(v["hit_pct"]), v["calls"]) for k, v in res["h133_hits"].items()),
                 res.get("reproduces_h133"))]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir")
    ap.add_argument("--from-npz")
    ap.add_argument("--out", required=True)
    ap.add_argument("--end", default=END, help="only for a smoke run on a slice; the registered span is the default")
    ap.add_argument("--draws", type=int, default=10000)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    t0 = time.time()
    extra = {}
    if a.from_npz:
        z = np.load(a.from_npz, allow_pickle=False)
        data = dict((c, dict((k, z["%s__%s" % (c, k)]) for k in ("edge", "y", "res", "close", "tms", "lo", "all_tms", "all_close")))
                    for c in ASSETS)
        if os.path.exists(os.path.join(a.out, "build.json")):
            extra = json.load(open(os.path.join(a.out, "build.json")))
    else:
        data, extra = build(a.fits_dir, a.end, say)
        np.savez_compressed(os.path.join(a.out, "lead.npz"),
                            **dict(("%s__%s" % (c, k), np.asarray(v)) for c, d in data.items() for k, v in d.items()))
        json.dump(extra, open(os.path.join(a.out, "build.json"), "w"), indent=1)
    smoke = a.end != END or a.draws != 10000
    if "h133_hits" in extra and not smoke:
        extra["reproduces_h133"] = bool(reproduces(extra["h133_hits"]))
        if not extra["reproduces_h133"]:
            json.dump(dict(extra, stopped="H133's hit rates are not reproduced; nothing of H150 was scored"),
                      open(os.path.join(a.out, "result.json"), "w"), indent=1)
            say("STOP: H133's strong-call hit rates are not reproduced (expected %s); nothing of H150 was scored" % (EXPECT,))
            return 2
    res = score(data, a.draws, a.end, say)
    res.update(extra)
    res["smoke"] = bool(smoke)
    res["seconds"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    txt = report(res)
    open(os.path.join(a.out, "report.md"), "w", encoding="utf-8").write(txt)
    say(txt)
    say("%sdone in %.0fs" % ("SMOKE " if smoke else "", time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
