# -*- coding: utf-8 -*-
"""H172 (registered 12 Dec 2026, 07:30 UTC, before this file): a confidence dial on the centred Lead of BTC and ETH. The
Lead is H133's own code (h133.load_group, leanprep.walk_forward_cached, h133.centred_probs, h133.odds_of); the dial is
the paper mind's own code (engine15/dial_mind.py); the trail Setups book is h130.book. Four pass conditions fixed in
research/HYPOTHESES.md. Research only; the evidence store and the bars are read, never written; the cached fits are a
COPY (the walk deletes fits it does not use).

    python research/h172_confidence_dial.py --cache <evcache folder with crypto/> --bars <folder with *_15m.csv>
        --fits-dir <a private copy> --work <private folder> --out research/out/h172_confidence_dial
    ... --from-work      (score again from the odds kept in --work, no refits)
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

import h126_bounce_add as h126  # noqa: E402
import h130_metals_members as h130  # noqa: E402
import h133_centred_prior as h133  # noqa: E402
from engine15 import data, dial_mind, evcache, labels, leanprep  # noqa: E402

ASSETS = ["BTCUSDT", "ETHUSDT"]
BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}
END = "2026-11-24 04:30"
SEED, DRAWS = 20261212172, 10000
SLACK = 3.0                                             # conditions 3 and 4, in R
SLOW = 480                                              # variant B's half-life
DAY_MS, WEEK_MS = 86400000, 7 * 86400000
MONDAY = 4 * DAY_MS                                     # 5 Jan 1970 was a Monday
BOOKS = ("base", "dial", "pair", "slow")
ms = lambda d: int(pd.Timestamp(d, tz="UTC").value // 10 ** 6)                       # noqa: E731
MID_MS, HOLD_MS, END_MS = ms(h126.MID), ms(h126.HOLD), ms(END)
PARTS = (("all", lambda t: np.ones(len(t), bool)), ("h1", lambda t: t < MID_MS), ("h2", lambda t: t >= MID_MS),
         ("holdout", lambda t: t >= HOLD_MS))


def dials(odds, G, tms):
    """Every book's dial per coin, and the primary's counted calls. The pair sums both coins' R and W."""
    k, RW, calls, n = dict((b, {}) for b in BOOKS), {}, {}, len(tms)
    for a in ASSETS:
        edge = odds[a][:, labels.UP] - odds[a][:, labels.DOWN]
        k["dial"][a], R, W, calls[a] = dial_mind.dial(edge, G["y"][a], G["res"][a], tms)
        RW[a] = (R, W)
        k["slow"][a] = dial_mind.dial(edge, G["y"][a], G["res"][a], tms, half=SLOW)[0]
        k["base"][a] = np.ones(n)
    both = dial_mind.k_of(sum(RW[a][0] for a in ASSETS), sum(RW[a][1] for a in ASSETS))
    for a in ASSETS:
        k["pair"][a] = both
    return k, calls


def cells(T):
    """Trades, total R, share won by entry time (whole span, halves, holdout) and the worst fall, both coins and each."""
    out = {}
    for name, x in [("both", T)] + [(a, T[T.coin == a]) for a in ASSETS]:
        c = {}
        for p, f in PARTS:
            z = x[f(x.t_in_ms.values)]
            c[p] = {"n": int(len(z)), "sum_r": float(z.r_mult.sum()),
                    "won_pct": float((z.r_mult > 0).mean() * 100) if len(z) else None}
        c["worst_fall_r"] = h126.fall_r(x.t_out_ms.values, x.r_mult.values)
        out[name] = c
    return out


def joined_longs(T):
    keep = np.zeros(len(T), bool)
    for a, bar in BARS.items():
        keep |= (T.coin.values == a) & (T.side.values == 1) & (T.lead_dir.values >= bar)
    return T[keep]


def weekly(T, weeks):
    """Summed R per UTC calendar week (Monday to Sunday) of the exit."""
    w = (T.t_out_ms.values.astype(np.int64) - MONDAY) // WEEK_MS
    s = pd.Series(T.r_mult.values).groupby(w).sum()
    return s.reindex(weeks).fillna(0.0).values


def paired(A, B):
    """Condition 2: d = A - B per week over every calendar week from the first exit to the last; weeks resampled."""
    w = (np.concatenate([A.t_out_ms.values, B.t_out_ms.values]).astype(np.int64) - MONDAY) // WEEK_MS
    weeks = np.arange(w.min(), w.max() + 1)
    d = weekly(A, weeks) - weekly(B, weeks)
    rng = np.random.default_rng(SEED)
    means = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(DRAWS)])
    return {"weeks": int(len(d)), "weeks_that_differ": int((np.abs(d) > 1e-9).sum()), "mean_d_r": float(d.mean()),
            "total_d_r": float(d.sum()), "share_at_or_below_zero": float((means <= 0).mean()),
            "range90_mean_d_r": [float(x) for x in np.percentile(means, [5, 95])]}


def rate(right):
    n, h = int(len(right)), int(np.sum(right))
    if not n:
        return {"calls": 0, "right": 0, "right_pct": None}
    p, z = h / n, 1.96
    mid, half = (p + z * z / 2 / n) / (1 + z * z / n), z * np.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / (1 + z * z / n)
    return {"calls": n, "right": h, "right_pct": p * 100, "range95_pct": [(mid - half) * 100, (mid + half) * 100]}


def premise(odds, G, tms, k, calls):
    """Are calls made while the dial is low worse? The counted calls (registered), then every strong call (extra)."""
    out = {"counted": {}, "every_strong_call": {}}
    C, E = [], []
    for a in ASSETS:
        c, _known, right = calls[a]
        C.append(pd.DataFrame({"coin": a, "t": tms[c], "k": k[a][c], "right": right}))
        edge = odds[a][:, labels.UP] - odds[a][:, labels.DOWN]
        s = np.flatnonzero(np.isfinite(edge) & (np.abs(edge) >= dial_mind.STRONG) & (G["y"][a] > 0)
                           & (np.arange(len(edge)) + G["res"][a] < len(edge)))
        E.append(pd.DataFrame({"coin": a, "t": tms[s], "k": k[a][s], "right": (edge[s] > 0) == (G["y"][a][s] == labels.UP)}))
    for key, parts in (("counted", C), ("every_strong_call", E)):
        F = pd.concat(parts, ignore_index=True)
        for name, x in [("both", F)] + [(a, F[F.coin == a]) for a in ASSETS]:
            out[key][name] = {}
            for p, f in PARTS:
                z = x[f(x.t.values)]
                low = z.k.values < 1
                out[key][name][p] = {"dial_below_1": rate(z.right.values[low]), "dial_at_1": rate(z.right.values[~low])}
        # the gap, with whole weeks resampled (both coins together). For every strong call this was added after the first
        # run had shown the hit rates: description only.
        F["low"], F["w"] = F.k < 1, (F.t - MONDAY) // WEEK_MS
        g = F.groupby("w").apply(lambda q: pd.Series({"lh": (q.right & q.low).sum(), "ln": q.low.sum(),
                                                      "hh": (q.right & ~q.low).sum(), "hn": (~q.low).sum()}),
                                 include_groups=False).values.astype(float)
        rng = np.random.default_rng(SEED + 1)
        gap = []
        for _ in range(DRAWS):
            s = g[rng.integers(0, len(g), len(g))].sum(axis=0)
            if s[1] and s[3]:
                gap.append((s[0] / s[1] - s[2] / s[3]) * 100)
        s = g.sum(axis=0)
        out[key + "_gap_pts"] = {"low_minus_full": float((s[0] / s[1] - s[2] / s[3]) * 100) if s[1] and s[3] else None,
                                 "range90": [float(x) for x in np.percentile(gap, [5, 95])] if gap else None}
    return out


def reproduction(base):
    """BASE's trades against H133's committed ones (entries before the span's end, same entry bar and side)."""
    out, ok, tot, dr = {}, 0, 0, []
    for a in ASSETS:
        H = pd.read_csv(os.path.join(ROOT, "research", "out", "h133_centred_prior", "trades_centred_%s.csv" % a))
        H = H[H.t_in_ms < END_MS]
        B = base[(base.coin == a) & (base.t_in_ms < END_MS)]
        m = H.merge(B, on=["t_in_ms", "side"], suffixes=("", "_b"))
        n = max(len(H), len(B))
        open_at_end = int((H.t_out_ms > END_MS).sum())
        out[a] = {"h133_trades": int(len(H)), "base_trades": int(len(B)), "matched": int(len(m)),
                  "matched_pct": len(m) / n * 100, "h133_trades_still_open_at_the_spans_end": open_at_end,
                  "largest_r_difference_on_matched": float((m.r_mult - m.r_mult_b).abs().max()),
                  "matched_with_r_within_0.001": int(((m.r_mult - m.r_mult_b).abs() < 1e-3).sum())}
        ok, tot = ok + len(m), tot + n
        dr.append((m.r_mult - m.r_mult_b).abs())
    out["matched_pct"] = ok / tot * 100
    out["is_h133s_lead"] = bool(out["matched_pct"] >= 99.0 and all(out[a]["matched_pct"] >= 99.0 for a in ASSETS))
    return out


def live_check(G, models, odds, k, say):
    """The paper mind's own path (dial_mind.odds on its 12,000-row window) against this file's, on the last row and the
    last 2,000; and what the dial adds to a step."""
    n = G["n"]
    prep = {"cfg": G["cfg"], "times": G["times"], "X": G["X"], "ready": G["ready"], "y": G["y"], "res": G["res"],
            "models": models, "birth_idx": G["birth_idx"], "lean_lo": G["birth_idx"], "px": G["px"], "ev": G["ev"]}
    from engine15 import centred_mind
    share, cache, info, took = {}, {}, {}, {}
    t = time.perf_counter()
    centred_mind.odds(prep, ASSETS, n, cache=cache, share=share)
    took["centred_odds_s"] = time.perf_counter() - t
    t = time.perf_counter()
    r0, od = dial_mind.odds(prep, ASSETS, n, share=share, cache=dict(cache), info=info)
    took["dial_odds_after_it_s"] = time.perf_counter() - t
    out = {"rows": int(n - r0), "took": took, "coins": {}}
    for a in ASSETS:
        e = (odds[a][r0:, labels.UP] - odds[a][r0:, labels.DOWN])
        out["coins"][a] = {"lead_gap_last_2000_pts": float(np.nanmax(np.abs(info[a]["edge"][-2000:] - e[-2000:])) * 100),
                           "k_gap_last_2000": float(np.max(np.abs(info[a]["k"][-2000:] - k[a][-2000:]))),
                           "k_last": float(info[a]["k"][-1]), "k_last_here": float(k[a][-1])}
    say("live path: %s" % json.dumps(out))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    for k_ in ("--cache", "--bars", "--fits-dir", "--work", "--out"):
        ap.add_argument(k_, required=True)
    ap.add_argument("--from-work", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    os.makedirs(a.work, exist_ok=True)
    evcache.CACHE_DIR, data.DATA_DIR = a.cache, a.bars
    say = lambda s: print(s, flush=True)                                             # noqa: E731
    t0 = time.time()
    G = h133.load_group("crypto", ASSETS, END)
    n, lo = G["n"], G["birth_idx"]
    tms = np.asarray(data.to_ms(G["times"]), dtype=np.int64)
    assert str(G["times"][-1])[:16] == END, "the store does not end where H172 says: %s" % G["times"][-1]
    odds_p, live_p = os.path.join(a.work, "base_odds.npz"), os.path.join(a.work, "live_check.json")
    if a.from_work:
        with np.load(odds_p) as z:
            odds = dict((m, z[m]) for m in ASSETS)
        live = json.load(open(live_p))
        k, calls = dials(odds, G, tms)
    else:
        probs, models, frep = leanprep.walk_forward_cached(G["X"], G["ready"], G["y"], G["cfg"], lo, G["floor"], n,
                                                           os.path.join(a.fits_dir, "crypto"))
        del probs
        gc.collect()
        say("%d sessions to %s; %d refits, %d from the cache (%.0fs)" % (n, G["times"][-1], frep["refits"], frep["reused"],
                                                                       time.time() - t0))
        probs, _shift = h133.centred_probs(G, models)
        odds, _stats = h133.odds_of(G, probs)
        del probs
        gc.collect()
        np.savez(odds_p, **odds)
        say("centred odds done (%.0fs)" % (time.time() - t0))
        k, calls = dials(odds, G, tms)
        live = live_check(G, models, odds, k["dial"], say)
        json.dump(live, open(live_p, "w"))
        del models
        gc.collect()
    P = {"cfg": G["cfg"], "assets": ASSETS, "times": G["times"], "ev": G["ev"], "px": G["px"], "birth_idx": lo}
    trades, res = {}, {"hypothesis": "H172", "end": END, "seed": SEED, "draws": DRAWS, "bars": BARS, "books": {}}
    for b in BOOKS:
        fr = []
        for m in ASSETS:
            o = odds if b == "base" else {m: dial_mind.turn(odds[m], k[b][m])}
            tr, _start, _delay = h130.book(dict(P, odds={"live": o}), m, h130.TRAIL, tms, n)
            tr["k_in"] = k["dial"][m][tr.i_in.values.astype(int) - 1 - _delay]       # the primary dial when it was decided
            fr.append(tr)
        T = pd.concat(fr, ignore_index=True)
        trades[b] = T
        if b in ("base", "dial"):
            for m in ASSETS:
                x = T[T.coin == m][["t_in_ms", "t_out_ms", "side", "p_in", "p_out", "why_in", "why_out", "r_mult",
                                    "lead_dir", "k_in"]]
                x.round(5).to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (b, m)), index=False, lineterminator="\n")
        res["books"][b] = {"every_setup": cells(T), "joined_longs": cells(joined_longs(T))}
        c = res["books"][b]["every_setup"]["both"]
        say("%s: %d trades %+.1fR | h1 %+.1fR | h2 %+.1fR | holdout %+.1fR | fall %.1fR (%.0fs)" % (
            b, c["all"]["n"], c["all"]["sum_r"], c["h1"]["sum_r"], c["h2"]["sum_r"], c["holdout"]["sum_r"],
            c["worst_fall_r"], time.time() - t0))
    res["reproduction"] = reproduction(trades["base"])
    say("reproduction: %s" % json.dumps(res["reproduction"]))
    res["paired_weeks"] = dict((b, paired(trades[b], trades["base"])) for b in BOOKS[1:])
    B, D = res["books"]["base"], res["books"]["dial"]
    be, de, bj, dj = B["every_setup"]["both"], D["every_setup"]["both"], B["joined_longs"]["both"], D["joined_longs"]["both"]
    res["conditions"] = {
        "1_total_r_above_base_in_both_halves": all(de[h]["sum_r"] > be[h]["sum_r"] for h in ("h1", "h2")),
        "2_paired_weeks_at_most_5pct": res["paired_weeks"]["dial"]["share_at_or_below_zero"] <= 0.05,
        "3_worst_fall_not_deeper_by_more_than_3r": de["worst_fall_r"] >= be["worst_fall_r"] - SLACK,
        "4_joined_longs_not_3r_below_in_either_half": all(dj[h]["sum_r"] >= bj[h]["sum_r"] - SLACK for h in ("h1", "h2"))}
    res["conditions"] = dict((x, bool(v)) for x, v in res["conditions"].items())
    res["verdict"] = ("no verdict: not H133's Lead" if not res["reproduction"]["is_h133s_lead"] else
                      "helped on history" if all(res["conditions"].values()) else "not shown to help")
    res["dial"] = {}
    for b in BOOKS[1:]:
        res["dial"][b] = {}
        for m in ASSETS:
            ok = np.isfinite(odds[m][:, 0])
            x = k[b][m]
            res["dial"][b][m] = dict((p, {"sessions": int((ok & f(tms)).sum()),
                                          "below_1_pct": float((x[ok & f(tms)] < 1).mean() * 100),
                                          "at_the_floor_pct": float((x[ok & f(tms)] <= dial_mind.FLOOR).mean() * 100)})
                                     for p, f in PARTS)
    res["premise"] = premise(odds, G, tms, k["dial"], calls)
    T = trades["base"]                                           # BASE's own setups by what the dial said when they were decided
    res["base_setups_by_dial"] = dict((name, dict((p, {"n": int(s.sum()), "sum_r": float(T.r_mult[s].sum()),
                                                       "mean_r": float(T.r_mult[s].mean()) if s.any() else None})
                                                  for p, f in PARTS for s in [sel & f(T.t_in_ms.values)]))
                                      for name, sel in (("dial_below_1", T.k_in.values < 1), ("dial_at_1", T.k_in.values >= 1)))
    key = lambda Z: set(zip(Z.coin, Z.t_in_ms, Z.side))                              # noqa: E731
    res["same_setups"] = {"in_both": len(key(trades["base"]) & key(trades["dial"])),
                          "only_base": len(key(trades["base"]) - key(trades["dial"])),
                          "only_dial": len(key(trades["dial"]) - key(trades["base"]))}
    res["live_path_check"] = live
    json.dump(res, open(os.path.join(a.out, "results.json"), "w", newline="\n"), indent=1)
    say("VERDICT %s %s" % (res["verdict"], json.dumps(res["conditions"])))
    say(json.dumps({"paired": res["paired_weeks"], "dial": res["dial"]["dial"], "same": res["same_setups"],
                    "by_dial": res["base_setups_by_dial"], "gap": [res["premise"][x + "_gap_pts"] for x in ("counted", "every_strong_call")],
                    "counted": res["premise"]["counted"]["both"]}, indent=1))
    say("done (%.0fs)" % (time.time() - t0))


if __name__ == "__main__":
    main()
