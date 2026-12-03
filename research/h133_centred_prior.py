# -*- coding: utf-8 -*-
"""H133 (registered 3 Dec 2026, 05:27 UTC, before this file): even odds at each card's training-average reading instead of
at a zero reading (CFG["even_prior"] leaves a standing lean on readings that are never negative). The live engine's fits
(a COPY of the cached fits), only the intercepts moved; trust, the Lead and the trail Setups book follow. Decides on the
members' book (BTC and ETH, joined at today's bars); WTI/Brent and gold/silver are described. Research only.

    python research/h133_centred_prior.py --fits-dir <folder with crypto/, energy/, metals/> --out <folder>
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
import h132_learned_spread as h132  # noqa: E402
from engine15 import data, evcache, labels, leanprep, model  # noqa: E402
from engine15.config import CFG, voting_for  # noqa: E402

GROUPS = (("crypto", ["BTCUSDT", "ETHUSDT"]), ("energy", ["WTI", "BRENT"]), ("metals", ["XAUUSD", "XAGUSD"]))
BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}
VARIANTS = ("live", "centred")


def load_group(group, assets, end):
    """The evidence, grades and prices of one group (h132.prep's first half, for any group)."""
    stores = {}
    for a in assets:
        st = evcache.AssetStore(os.path.join(evcache.CACHE_DIR, group, a))
        if not st.load():
            raise RuntimeError("no evidence store for %s/%s" % (group, a))
        stores[a] = st
    full = pd.DatetimeIndex(pd.to_datetime(stores[assets[0]].times_ms(), unit="ms", utc=True))
    for a in assets[1:]:
        if not np.array_equal(stores[a].times_ms(), stores[assets[0]].times_ms()):
            raise RuntimeError("stores of %s disagree on rows" % group)
    n = int(full.searchsorted(pd.Timestamp(end, tz="UTC"), side="right"))
    times = full[:n]
    cfg = dict(CFG, assets=tuple(assets), birth=CFG["birth"], voting=voting_for(group))
    if group in CFG.get("group_horizon", {}):
        cfg["horizon"] = CFG["group_horizon"][group]
    ev, X, ready, y, res, px = {}, {}, {}, {}, {}, {}
    for a in assets:
        st = stores[a]
        ev[a] = st.frame(full).iloc[:n]
        X[a] = st.X()[:n]
        ready[a] = st.ready()[:n]
        b = data.load(a).reindex(times)
        if b["close"].isna().any():
            raise RuntimeError("%s: stored sessions without a bar" % a)
        px[a] = dict((k, b[k].values.astype(float)) for k in ("open", "high", "low", "close"))
        unit = (cfg["barrier_atr"] * ev[a]["atr1h"]).values
        y[a], res[a] = labels.triple_barrier(px[a]["open"], px[a]["high"], px[a]["low"], unit, cfg["horizon"])
    birth_idx = int(times.searchsorted(pd.Timestamp(cfg["birth"], tz="UTC")))
    floor_idx = int(times.searchsorted(pd.Timestamp(cfg.get("train_floor", cfg["birth"]), tz="UTC")))
    return {"cfg": cfg, "assets": list(assets), "times": times, "ev": ev, "X": X, "ready": ready, "y": y, "res": res,
            "px": px, "n": n, "birth_idx": birth_idx, "floor": min(floor_idx, birth_idx)}


def centre(W, xbar_cols):
    """The registered intercepts: even odds between up and down at the training-average reading."""
    W = W.copy()
    if W.shape[1] <= 1:
        return W
    assert abs(W[0, 0] - W[1, 0]) < 1e-9, "even_prior should leave the two intercepts level"
    d = float((W[0, 1:] - W[1, 1:]) @ xbar_cols)
    W[0, 0] -= d / 2.0
    W[1, 0] += d / 2.0
    return W


def centred_probs(G, models):
    """Every voice's calls with the centred intercepts, refit by refit, on the very chunks the live walk used."""
    cfg, assets, n, b0 = G["cfg"], G["assets"], G["n"], G["birth_idx"]
    H, every, span, step = cfg["horizon"], cfg["refit_every"], cfg["train_days"] * 96, cfg["train_step"]
    V = len(model.VOICES)
    probs = dict((a, np.full((n - b0, V, 3), np.nan)) for a in assets)
    shift = []
    for s, fitted, _rows in models:
        rows = np.arange(max(G["floor"], s - H - span + 1), s - H + 1, step)
        tot, cnt = None, 0
        for a in assets:
            sel = rows[G["ready"][a][rows] & (G["y"][a][rows] >= 0)]
            if len(sel):
                xs = np.asarray(G["X"][a][sel], dtype=float).sum(axis=0)
                tot = xs if tot is None else tot + xs
                cnt += len(sel)
        xbar = tot / cnt
        chunk = slice(s, min(s + every, n))
        Xc = dict((a, np.asarray(G["X"][a][chunk])) for a in assets)
        for vi, v in enumerate(model.VOICES):
            cols = model._COLS[v]
            W = centre(fitted[v], xbar[cols]) if cols else fitted[v]
            if v == "levels":
                shift.append(float(W[0, 0] - W[1, 0]))
            for a in assets:
                pr = model.predict(W, Xc[a][:, cols])
                pr[~G["ready"][a][chunk]] = np.nan
                probs[a][chunk.start - b0:chunk.stop - b0, vi] = pr
    return dict((a, leanprep.Tail(p, b0, n)) for a, p in probs.items()), shift


def odds_of(G, probs):
    """The live mixing rule on these voices' calls: trust learned on their own graded calls, voting cards only, cap
    0.40, silent cards out. -> ({asset: odds (n, 3)}, stats)."""
    cfg, assets, n, lo = G["cfg"], G["assets"], G["n"], G["birth_idx"]
    raw = leanprep.trust_tail(probs, G["y"], G["res"], cfg, lo, n)
    names = model.VOICE_NAMES
    votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in names])
    voted = raw * votes
    voted = voted / voted.sum(axis=1, keepdims=True)
    li = names.index("levels")
    out, stats = {}, {}
    for a in assets:
        Xa = np.asarray(G["X"][a][lo:n])
        speaks = np.stack([(np.abs(Xa[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v] else np.zeros(n - lo, bool)
                           for v in names], axis=1)
        del Xa
        w = h132.live_weights(voted, speaks, cfg["trust_cap"])
        o = np.full((n, 3), np.nan)
        o[lo:] = model.mix(probs[a].arr, w)
        out[a] = o
        pl = probs[a].arr[:, li, :]
        lean = pl[:, labels.UP] - pl[:, labels.DOWN]
        ok = np.isfinite(lean)
        lead = (o[lo:, labels.UP] - o[lo:, labels.DOWN])
        okl = np.isfinite(lead)
        stats[a] = {"levels_leans_down_pct": float((lean[ok] < 0).mean() * 100) if ok.any() else None,
                    "levels_lean_median_pts": float(np.median(lean[ok]) * 100) if ok.any() else None,
                    "levels_trust_median": float(np.median(w[:, li])) if votes[li] else 0.0,
                    "lead_short_pct": float((lead[okl] < 0).mean() * 100) if okl.any() else None,
                    "lead_abs_median_pts": float(np.median(np.abs(lead[okl])) * 100) if okl.any() else None,
                    "lead_5_or_more_pct": float((np.abs(lead[okl]) >= 0.05).mean() * 100) if okl.any() else None}
    return out, stats


def all_hits(o, y, res, tms, lo, n, cuts):
    """Every call graded up or down (any Lead), grade known by the end of the span: [right, calls]."""
    edge = o[lo:n, labels.UP] - o[lo:n, labels.DOWN]
    yy = y[lo:n]
    k = np.arange(lo, n)
    ok = np.isfinite(edge) & (edge != 0) & (yy > 0) & (k + res[lo:n] < n)
    hit = ((edge > 0) & (yy == labels.UP)) | ((edge < 0) & (yy == labels.DOWN))
    t = tms[lo:n]
    return dict((name, [int(hit[ok & sel].sum()), int((ok & sel).sum())])
                for name, sel in (("all", np.ones(n - lo, bool)), ("h1", t < cuts[0]), ("h2", t >= cuts[0]),
                                  ("holdout", t >= cuts[1])))


def part(x, mid_ms, hold_ms):
    out = {}
    sels = (("all", np.ones(len(x), bool)), ("h1", x.t_in_ms < mid_ms), ("h2", x.t_in_ms >= mid_ms),
            ("holdout", x.t_in_ms >= hold_ms)) + tuple((c, x.coin == c) for c in sorted(set(x.coin)))
    for k, sel in sels:
        z = x[np.asarray(sel)]
        out[k] = {"n": int(len(z)), "sum_r": float(z.r_mult.sum()), "won_pct": float((z.r_mult > 0).mean() * 100) if len(z) else None}
    for c in sorted(set(x.coin)):
        for k, sel in (("h1", x.t_in_ms < mid_ms), ("h2", x.t_in_ms >= mid_ms), ("holdout", x.t_in_ms >= hold_ms)):
            z = x[np.asarray(sel) & (x.coin == c).values]
            out["%s_%s" % (c, k)] = {"n": int(len(z)), "sum_r": float(z.r_mult.sum())}
    out["worst_fall_r"] = h126.fall_r(x.t_out_ms.values, x.r_mult.values)
    return out


def pct(hc):
    return (hc[0] / hc[1] * 100) if hc[1] else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--groups", default="crypto,energy,metals")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    mid_ms, hold_ms = (pd.Timestamp(d, tz="UTC").value // 10 ** 6 for d in (h126.MID, h126.HOLD))
    want = a.groups.split(",")
    res = {"end": h126.END, "bars": BARS, "groups": {}}
    for group, assets in GROUPS:
        if group not in want:
            continue
        t0 = time.time()
        G = load_group(group, assets, h126.END)
        n = G["n"]
        tms = np.asarray(data.to_ms(G["times"]), dtype=np.int64)
        probs, models, frep = leanprep.walk_forward_cached(G["X"], G["ready"], G["y"], G["cfg"], G["birth_idx"],
                                                           G["floor"], n, os.path.join(a.fits_dir, group))
        say("%s: %d sessions; %d refits, %d from the cache (%.0fs)" % (group, n, frep["refits"], frep["reused"],
                                                                     time.time() - t0))
        odds, stats = {}, {}
        odds["live"], stats["live"] = odds_of(G, probs)
        del probs
        gc.collect()
        probs, shift = centred_probs(G, models)
        odds["centred"], stats["centred"] = odds_of(G, probs)
        del probs, models
        gc.collect()
        gres = {"stats": stats, "levels_intercept_gap_median": float(np.median(shift)) if shift else None, "variants": {}}
        P = {"cfg": G["cfg"], "assets": assets, "times": G["times"], "ev": G["ev"], "px": G["px"], "y": G["y"],
             "res": G["res"], "birth_idx": G["birth_idx"]}
        for v in VARIANTS:
            pv = dict(P, odds={"live": odds[v]})
            frames, eh, ah = [], {}, {}
            for m in assets:
                tr, start_ms, _d = h130.book(pv, m, h130.TRAIL, tms, n)
                tr.to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (v, m)), index=False)
                frames.append(tr)
                lo = int(np.searchsorted(tms, start_ms))
                eh[m] = h132.hits(odds[v][m], G["y"][m], G["res"][m], tms, lo, n, (mid_ms, hold_ms))
                ah[m] = all_hits(odds[v][m], G["y"][m], G["res"][m], tms, lo, n, (mid_ms, hold_ms))
            T = pd.concat(frames, ignore_index=True)
            pool = lambda d: dict((k, [sum(d[m][k][0] for m in assets), sum(d[m][k][1] for m in assets)])   # noqa: E731
                                  for k in ("all", "h1", "h2", "holdout"))
            cell = {"every_setup": part(T, mid_ms, hold_ms),
                    "edge_hit": dict((k, {"calls": c, "hit_pct": pct([h, c])}) for k, (h, c) in pool(eh).items()),
                    "all_hit": dict((k, {"calls": c, "hit_pct": pct([h, c])}) for k, (h, c) in pool(ah).items())}
            if group == "crypto":
                cell["joined"] = part(h130.joined(T, BARS), mid_ms, hold_ms)
            gres["variants"][v] = cell
            j = cell.get("joined") or cell["every_setup"]
            say("%s %s %s: all %d %+.1fR | h1 %d %+.1fR | h2 %d %+.1fR | holdout %d %+.1fR | fall %.1fR | every setup %+.1fR"
                % (group, v, "joined" if "joined" in cell else "every", j["all"]["n"], j["all"]["sum_r"], j["h1"]["n"],
                   j["h1"]["sum_r"], j["h2"]["n"], j["h2"]["sum_r"], j["holdout"]["n"], j["holdout"]["sum_r"],
                   j["worst_fall_r"], cell["every_setup"]["all"]["sum_r"]))
            say("   edge hit %s | all-call hit %s" % (
                " ".join("%s %.2f%% (%d)" % (k, x["hit_pct"] or 0, x["calls"]) for k, x in cell["edge_hit"].items()),
                " ".join("%s %.2f%%" % (k, x["hit_pct"] or 0) for k, x in cell["all_hit"].items())))
            say("   %s" % json.dumps(dict((m, dict((k, round(x, 2) if isinstance(x, float) else x)
                                                   for k, x in stats[v][m].items())) for m in assets)))
        if group == "crypto":
            L, C = gres["variants"]["live"], gres["variants"]["centred"]
            chk = {"h1_sum_r_above_live": C["joined"]["h1"]["sum_r"] > L["joined"]["h1"]["sum_r"],
                   "h2_sum_r_above_live": C["joined"]["h2"]["sum_r"] > L["joined"]["h2"]["sum_r"],
                   "hit_not_below_live_both_halves": all(C["edge_hit"][h]["hit_pct"] is not None and
                                                         C["edge_hit"][h]["hit_pct"] >= L["edge_hit"][h]["hit_pct"]
                                                         for h in ("h1", "h2"))}
            res["bar"] = dict((k, bool(x)) for k, x in chk.items())
            res["verdict"] = "survives" if all(chk.values()) else "not shown to help"
            res["reproduces_h130"] = [L["joined"]["all"]["n"], round(L["joined"]["all"]["sum_r"], 1), "expected 1507 44.0"]
            say("VERDICT %s %s; live reproduces H130: %s" % (res["verdict"], res["bar"], res["reproduces_h130"]))
        res["groups"][group] = gres
        json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
        del G, odds, P
        gc.collect()
    res["done"] = True
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    say("done")


if __name__ == "__main__":
    main()
