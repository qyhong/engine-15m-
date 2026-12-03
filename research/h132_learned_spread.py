# -*- coding: utf-8 -*-
"""H132 (registered 3 Dec 2026, 04:44 UTC, before this file): the say of the cards behind the leader. The live mix
(leader cut to 40%, the excess shared out over cards that all sit on the trust floor, so equally) against handing the
excess on by learned trust, on the members' book: the trail Setups rule on BTC and ETH through the engine's own
shadows.run, joined at today's Lead bars. Research only; reads the evidence store and a COPY of the cached fits.

    python research/h132_learned_spread.py --fits-dir <folder with crypto/> --out <folder>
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
from engine15 import data, evcache, labels, leanprep, model  # noqa: E402
from engine15.config import CFG, voting_for  # noqa: E402

GROUP, ASSETS = "crypto", ["BTCUSDT", "ETHUSDT"]
BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}
DROP = ("cbprem", "basis")
VARIANTS = ("live", "learned", "nocap", "drop2")
DECIDES = "learned"
EDGE_BAR = 0.05
U_MIN = 1e-12


def loss_sums(probs, y, res, cfg, lo, n):
    """leanprep.trust_tail's own arithmetic, returning the decayed loss sums S too. -> (S, shares)."""
    assets = list(probs)
    V = probs[assets[0]].shape[1]
    arriving = np.zeros((n - lo, V))
    for a in assets:
        L = model.losses(probs[a].arr, y[a][lo:n])
        idx = np.where(np.isfinite(L[:, 0]))[0]
        r = res[a][lo:n]
        idx = idx[idx + lo + r[idx] < n]
        np.add.at(arriving, idx + r[idx], L[idx])
    decay = 0.5 ** (1.0 / cfg["trust_halflife"])
    eta, floor = cfg["trust_eta"], cfg["trust_floor"]
    Sall = np.empty((n - lo, V))
    out = np.empty((n - lo, V))
    S = np.zeros(V)
    for s in range(n - lo):
        S = decay * S + arriving[s]
        Sall[s] = S
        w = np.exp(-eta * (S - S.min()))
        w = np.maximum(w / w.sum(), floor)
        out[s] = w / w.sum()
    return Sall, out


def live_weights(voted, speaks, cap):
    """leanprep.prepare_live's two steps (cap, silent voices out, cap again)."""
    trust = model.cap_shares(voted, cap)
    w = trust * speaks
    tot = w.sum(axis=1, keepdims=True)
    w = np.where(tot > 0, w / np.where(tot > 0, tot, 1.0), trust)
    return model.cap_shares(w, cap)


def learned_weights(S, votes, speaks, cfg):
    """The registered rule: the voting cards that speak share the say by their weight BEFORE the floor."""
    vm = votes > 0
    Sv = np.where(vm[None, :], S, np.inf)
    u = np.exp(-cfg["trust_eta"] * (Sv - Sv.min(axis=1, keepdims=True)))
    u = np.where(vm[None, :], np.maximum(u, U_MIN), 0.0)
    m = u * speaks
    none = m.sum(axis=1, keepdims=True) <= 0
    m = np.where(none, u, m)
    has = m > 0
    w = m / m.sum(axis=1, keepdims=True)
    w = model.cap_shares(w, cfg["trust_cap"])
    w = np.where(has, np.maximum(w, cfg["trust_floor"]), 0.0)
    w = w / w.sum(axis=1, keepdims=True)
    return model.cap_shares(w, cfg["trust_cap"])


def prep(fits_dir, end, log=print):
    """h120.prep_group for crypto, with the mixing variants and the grades kept."""
    stores = {}
    for a in ASSETS:
        st = evcache.AssetStore(os.path.join(evcache.CACHE_DIR, GROUP, a))
        if not st.load():
            raise RuntimeError("no evidence store for %s" % a)
        stores[a] = st
    full = pd.DatetimeIndex(pd.to_datetime(stores[ASSETS[0]].times_ms(), unit="ms", utc=True))
    for a in ASSETS[1:]:
        if not np.array_equal(stores[a].times_ms(), stores[ASSETS[0]].times_ms()):
            raise RuntimeError("stores disagree on rows")
    n = int(full.searchsorted(pd.Timestamp(end, tz="UTC"), side="right"))
    times = full[:n]
    cfg = dict(CFG, assets=tuple(ASSETS), birth=CFG["birth"], voting=voting_for(GROUP))
    ev, X, ready, y, res, px = {}, {}, {}, {}, {}, {}
    for a in ASSETS:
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
    t0 = time.time()
    probs, _models, frep = leanprep.walk_forward_cached(X, ready, y, cfg, birth_idx, min(floor_idx, birth_idx), n,
                                                        fits_dir)
    log("%d sessions to %s; %d refits, %d from the cache (%.0fs)" % (
        n, str(times[-1])[:16], frep["refits"], frep["reused"], time.time() - t0))
    lo = birth_idx
    S, raw = loss_sums(probs, y, res, cfg, lo, n)
    ref = leanprep.trust_tail(probs, y, res, cfg, lo, n)
    assert np.allclose(raw, ref, atol=1e-12), "the loss sums do not reproduce leanprep.trust_tail"
    del ref
    names = model.VOICE_NAMES
    votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in names])
    votes2 = np.array([1.0 if (v in cfg["voting"] and v not in DROP) else 0.0 for v in names])
    assert int(votes.sum()) - int(votes2.sum()) == len(DROP)
    voted = raw * votes
    voted = voted / voted.sum(axis=1, keepdims=True)
    voted2 = raw * votes2
    voted2 = voted2 / voted2.sum(axis=1, keepdims=True)
    cap = cfg["trust_cap"]
    vi = [i for i, v in enumerate(names) if votes[i] > 0]
    # how the say was shared in history (no outcome in this block)
    diag = {"voices": len(names), "voting": [names[i] for i in vi], "floor_times_voices": cfg["trust_floor"] * len(names)}
    pre = voted[:, vi]
    top = pre.max(axis=1)
    rest_equal = np.array([np.ptp(np.sort(r)[:-1]) < 1e-9 for r in pre[::16]])
    diag["live_before_cap"] = {
        "leader_above_cap_pct": float((top > cap).mean() * 100),
        "all_voters_equal_pct": float((np.ptp(pre, axis=1) < 1e-9).mean() * 100),
        "others_all_equal_pct_sampled": float(rest_equal.mean() * 100),
        "leader_median_share": float(np.median(top)),
        "leader_by_card_pct": dict((names[vi[j]], float(((pre.argmax(axis=1) == j) & (np.ptp(pre, axis=1) >= 1e-9)).mean() * 100))
                                   for j in range(len(vi)))}
    lead_all = S.argmin(axis=1)
    diag["lowest_loss_voice_is_a_voter_pct"] = float(np.isin(lead_all, vi).mean() * 100)
    diag["last_row"] = {"time": str(times[n - 1])[:16],
                        "live_after_cap": dict((names[i], round(float(model.cap_shares(voted[-1:], cap)[0, i]), 4)) for i in vi),
                        "loss_sum_minus_best_voter": dict((names[i], round(float(S[-1, i] - S[-1, vi].min()), 3)) for i in vi)}
    odds, wstat = dict((k, {}) for k in VARIANTS), dict((k, {}) for k in VARIANTS)
    for a in ASSETS:
        Xa = np.asarray(X[a][lo:n])
        speaks = np.stack([(np.abs(Xa[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v] else np.zeros(n - lo, bool)
                           for v in names], axis=1)
        del Xa
        for key in VARIANTS:
            if key == "live":
                w = live_weights(voted, speaks, cap)
            elif key == "nocap":
                w = live_weights(voted, speaks, None)
            elif key == "drop2":
                w = live_weights(voted2, speaks, cap)
            else:
                w = learned_weights(S, votes, speaks, cfg)
            assert np.allclose(w.sum(axis=1), 1.0, atol=1e-9)
            o = np.full((n, 3), np.nan)
            o[lo:] = model.mix(probs[a].arr, w)
            odds[key][a] = o
            srt = np.sort(w, axis=1)
            wstat[key][a] = {"top_median": float(np.median(srt[:, -1])), "second_median": float(np.median(srt[:, -2])),
                             "third_median": float(np.median(srt[:, -3])),
                             "cards_with_5pct_or_more_median": float(np.median((w >= 0.05 - 1e-9).sum(axis=1))),
                             "top_above_cap_pct": float((srt[:, -1] > cap + 1e-9).mean() * 100),
                             "cbprem_mean": float(w[:, names.index("cbprem")].mean()),
                             "basis_mean": float(w[:, names.index("basis")].mean()),
                             "last_row": dict((names[i], round(float(w[-1, i]), 4)) for i in vi)}
        del speaks
        probs[a] = None
    del probs, X, S, raw
    gc.collect()
    return {"cfg": cfg, "assets": list(ASSETS), "times": times, "ev": ev, "px": px, "odds": odds, "y": y, "res": res,
            "birth_idx": birth_idx, "diag": diag, "wstat": wstat}


def hits(o, y, res, tms, lo, n, cuts):
    """Claimed-edge calls (|P(up) - P(down)| >= 5 points) graded up or down, grade known by the end of the span."""
    edge = o[lo:n, labels.UP] - o[lo:n, labels.DOWN]
    yy = y[lo:n]
    k = np.arange(lo, n)
    ok = np.isfinite(edge) & (np.abs(edge) >= EDGE_BAR) & (yy > 0) & (k + res[lo:n] < n)
    hit = ((edge > 0) & (yy == labels.UP)) | ((edge < 0) & (yy == labels.DOWN))
    t = tms[lo:n]
    out = {}
    for name, sel in (("all", np.ones(n - lo, bool)), ("h1", t < cuts[0]), ("h2", t >= cuts[0]), ("holdout", t >= cuts[1])):
        m = ok & sel
        out[name] = [int(hit[m].sum()), int(m.sum())]
    graded = np.isfinite(edge) & (yy > 0) & (k + res[lo:n] < n)
    out["up_share_of_graded"] = float((yy[graded] == labels.UP).mean() * 100)
    return out


def part(x, mid_ms, hold_ms):
    out = {}
    for k, sel in (("all", np.ones(len(x), bool)), ("h1", x.t_in_ms < mid_ms), ("h2", x.t_in_ms >= mid_ms),
                   ("holdout", x.t_in_ms >= hold_ms), ("BTC", x.coin == "BTCUSDT"), ("ETH", x.coin == "ETHUSDT")):
        z = x[np.asarray(sel)]
        out[k] = {"n": int(len(z)), "sum_r": float(z.r_mult.sum()), "mean_r": float(z.r_mult.mean()) if len(z) else None,
                  "won_pct": float((z.r_mult > 0).mean() * 100) if len(z) else None}
    for c, lab in (("BTCUSDT", "BTC"), ("ETHUSDT", "ETH")):
        for k, sel in (("h1", x.t_in_ms < mid_ms), ("h2", x.t_in_ms >= mid_ms), ("holdout", x.t_in_ms >= hold_ms)):
            z = x[np.asarray(sel) & (x.coin == c).values]
            out["%s_%s" % (lab, k)] = {"n": int(len(z)), "sum_r": float(z.r_mult.sum())}
    out["worst_fall_r"] = h126.fall_r(x.t_out_ms.values, x.r_mult.values)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    t0 = time.time()
    P = prep(os.path.join(a.fits_dir, GROUP), h126.END, log=say)
    json.dump({"diag": P["diag"], "weights": P["wstat"]}, open(os.path.join(a.out, "shares.json"), "w"), indent=1)
    say("shares: %s" % json.dumps(P["diag"]["live_before_cap"]))
    n = len(P["times"])
    tms = np.asarray(data.to_ms(P["times"]), dtype=np.int64)
    mid_ms, hold_ms = (pd.Timestamp(d, tz="UTC").value // 10 ** 6 for d in (h126.MID, h126.HOLD))
    res = {"end": h126.END, "bars": BARS, "variants": {}, "diag": P["diag"], "weights": P["wstat"]}
    signs = {}
    for v in VARIANTS:
        pv = dict(P, odds={"live": P["odds"][v]})
        frames, hh = [], {}
        for m in ASSETS:
            tr, start_ms, _delay = h130.book(pv, m, h130.TRAIL, tms, n)
            tr.to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (v, m)), index=False)
            frames.append(tr)
            lo = int(np.searchsorted(tms, start_ms))
            hh[m] = hits(P["odds"][v][m], P["y"][m], P["res"][m], tms, lo, n, (mid_ms, hold_ms))
            o = P["odds"][v][m][lo:n]
            signs[(v, m)] = np.sign(o[:, labels.UP] - o[:, labels.DOWN])
        T = pd.concat(frames, ignore_index=True)
        J = h130.joined(T, BARS)
        pooled = dict((k, [sum(hh[m][k][0] for m in ASSETS), sum(hh[m][k][1] for m in ASSETS)])
                      for k in ("all", "h1", "h2", "holdout"))
        res["variants"][v] = {
            "joined": part(J, mid_ms, hold_ms), "every_setup": part(T, mid_ms, hold_ms),
            "edge_calls": dict((k, {"calls": c, "hit_pct": (h / c * 100) if c else None}) for k, (h, c) in pooled.items()),
            "edge_calls_by_coin": dict((m, dict((k, {"calls": hh[m][k][1],
                                                     "hit_pct": (hh[m][k][0] / hh[m][k][1] * 100) if hh[m][k][1] else None})
                                                for k in ("all", "h1", "h2", "holdout"))) for m in ASSETS),
            "up_share_of_graded": dict((m, hh[m]["up_share_of_graded"]) for m in ASSETS)}
        j, e = res["variants"][v]["joined"], res["variants"][v]["edge_calls"]
        say("%s joined: all %d %+.1fR | h1 %d %+.1fR | h2 %d %+.1fR | holdout %d %+.1fR | BTC %+.1fR ETH %+.1fR | fall %.1fR "
            "| every setup %d %+.1fR" % (v, j["all"]["n"], j["all"]["sum_r"], j["h1"]["n"], j["h1"]["sum_r"], j["h2"]["n"],
                                         j["h2"]["sum_r"], j["holdout"]["n"], j["holdout"]["sum_r"], j["BTC"]["sum_r"],
                                         j["ETH"]["sum_r"], j["worst_fall_r"], res["variants"][v]["every_setup"]["all"]["n"],
                                         res["variants"][v]["every_setup"]["all"]["sum_r"]))
        say("%s edge calls: %s" % (v, " | ".join("%s %d %.2f%%" % (k, e[k]["calls"], e[k]["hit_pct"] or 0) for k in e)))
    for v in VARIANTS[1:]:
        res["variants"][v]["side_differs_pct"] = {}
        for m in ASSETS:
            both = (signs[("live", m)] != 0) & (signs[(v, m)] != 0)
            res["variants"][v]["side_differs_pct"][m] = float((signs[("live", m)][both] != signs[(v, m)][both]).mean() * 100)
    L, D = res["variants"]["live"], res["variants"][DECIDES]
    chk = {"h1_sum_r_above_live": D["joined"]["h1"]["sum_r"] > L["joined"]["h1"]["sum_r"],
           "h2_sum_r_above_live": D["joined"]["h2"]["sum_r"] > L["joined"]["h2"]["sum_r"],
           "hit_not_below_live_both_halves": all(D["edge_calls"][h]["hit_pct"] is not None and
                                                 D["edge_calls"][h]["hit_pct"] >= L["edge_calls"][h]["hit_pct"]
                                                 for h in ("h1", "h2"))}
    res["bar"] = dict((k, bool(x)) for k, x in chk.items())
    res["verdict"] = "survives" if all(chk.values()) else "not shown to help"
    res["reproduces_h130"] = {"joined": L["joined"]["all"]["n"], "sum_r": round(L["joined"]["all"]["sum_r"], 1),
                              "expected": [1507, 44.0]}
    res["seconds"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    say("%s %s; live reproduces H130: %s" % (res["verdict"], res["bar"], res["reproduces_h130"]))


if __name__ == "__main__":
    main()
