# -*- coding: utf-8 -*-
"""H151 (registered 8 Dec 2026, 12:16 UTC, before this file): a better helper for the VIP members' longs. Can BTC and
ETH both make 49R on the centred Lead (live since think15-v5.2.17) without curve-fitting? Eight candidates fixed in
research/HYPOTHESES.md: three bar / join rules and one two-Lead rule on today's centred book, four changes to how the
Lead is computed (centring per coin, trust per coin, both, centring only the never-negative readings). The winner is
chosen on the first half only and graded by five points per coin. H133's own code builds every Lead (h133.load_group,
leanprep.walk_forward_cached, h133.odds_of, model.centre_intercepts) and H130's runs the trail book. Research only;
reads a COPY of the cached fits; changes nothing.

    python research/h151_eth_longs_centred.py --fits-dir <folder with crypto/> --out <folder>
"""
import argparse
import gc
import json
import os
import sys
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h126_bounce_add as h126  # noqa: E402
import h130_metals_members as h130  # noqa: E402
import h132_learned_spread as h132  # noqa: E402
import h133_centred_prior as h133  # noqa: E402
from engine15 import data, labels, leanprep, model, shadows  # noqa: E402
from engine15 import members_view as mv  # noqa: E402

BTC, ETH = "BTCUSDT", "ETHUSDT"
ASSETS = [BTC, ETH]
BARS = {BTC: 5.0, ETH: 3.0}
GRID = tuple(float(b) for b in range(0, 9))
START = "2020-02-05"                                   # H135's start of the year count
TARGET = {BTC: 49.0, ETH: 49.1}
EXPECT = {"old": {BTC: (197, 37.5), ETH: (299, 49.1)}, "today": {BTC: (231, 49.3), ETH: (358, 23.2)}}
ENGINE_MARGIN, FALL_SLACK, BTC_HOLD_SLACK = 3.0, 2.0, 1.0
MID_MS, HOLD_MS, END_MS, START_MS = (pd.Timestamp(d, tz="UTC").value // 10 ** 6
                                     for d in (h126.MID, h126.HOLD, h126.END, START))
YEARS = (END_MS - START_MS) / (365.25 * 86400e3)
# (key, list number, name, kind, engine change?)
CANDS = (("c1_walk_bar", 1, "Walk-forward bar per coin (H135 F)", "vault bar change", False),
         ("c2_eth_matched_bar", 2, "ETH bar matched to the old bar's pickiness", "vault bar change", False),
         ("c3_btc_agrees", 3, "ETH long only when BTC's Lead agrees", "vault rule change", False),
         ("c4_both_leads", 4, "ETH long only when both Leads pass", "ENGINE CHANGE (second Lead in the feed)", True),
         ("c5_centring_per_coin", 5, "Centring per coin", "ENGINE CHANGE (the Lead itself)", True),
         ("c6_trust_per_coin", 6, "Trust per coin", "ENGINE CHANGE (the Lead itself)", True),
         ("c7_centring_and_trust_per_coin", 7, "Centring per coin and trust per coin", "ENGINE CHANGE (the Lead itself)", True),
         ("c8_centre_nonneg_only", 8, "Centre only the never-negative readings", "ENGINE CHANGE (the Lead itself)", True))


def probs_variant(G, models, mode):
    """Every voice's calls. mode: "old" (the intercepts even_prior leaves), "pooled" (H133: x_bar over both coins'
    training rows; today's live Lead), "per_coin" (x_bar over the coin's own training rows), "nonneg" (pooled x_bar,
    but only readings never below zero in the refit's training rows count)."""
    cfg, n, b0 = G["cfg"], G["n"], G["birth_idx"]
    H, every, span, step = cfg["horizon"], cfg["refit_every"], cfg["train_days"] * 96, cfg["train_step"]
    V = len(model.VOICES)
    probs = dict((a, np.full((n - b0, V, 3), np.nan)) for a in ASSETS)
    info = {"refits": 0, "nonneg_readings": [], "per_coin_fallbacks": 0}
    for s, fitted, _rows in models:
        info["refits"] += 1
        xb = {}
        if mode != "old":
            rows = np.arange(max(G["floor"], s - H - span + 1), s - H + 1, step)
            tot, cnt, lo_min, own = None, 0, None, {}
            for a in ASSETS:
                sel = rows[G["ready"][a][rows] & (G["y"][a][rows] >= 0)]
                if len(sel):
                    Xs = np.asarray(G["X"][a][sel], dtype=float)
                    xs = Xs.sum(axis=0)
                    tot = xs if tot is None else tot + xs
                    cnt += len(sel)
                    mn = Xs.min(axis=0)
                    lo_min = mn if lo_min is None else np.minimum(lo_min, mn)
                    own[a] = xs / len(sel)
            pooled = tot / cnt
            if mode == "nonneg":
                keep = lo_min >= 0
                info["nonneg_readings"].append(int(keep.sum()))
                pooled = np.where(keep, pooled, 0.0)             # a signed reading keeps even odds at zero
            for a in ASSETS:
                if mode == "per_coin":
                    if a not in own:
                        info["per_coin_fallbacks"] += 1
                    xb[a] = own.get(a, pooled)
                else:
                    xb[a] = pooled
        chunk = slice(s, min(s + every, n))
        for vi, v in enumerate(model.VOICES):
            cols = model._COLS[v]
            for a in ASSETS:
                W = model.centre_intercepts(fitted[v], xb[a][cols]) if (mode != "old" and cols) else fitted[v]
                pr = model.predict(W, np.asarray(G["X"][a][chunk])[:, cols])
                pr[~G["ready"][a][chunk]] = np.nan
                probs[a][chunk.start - b0:chunk.stop - b0, vi] = pr
    info["readings_total"] = int(np.asarray(G["X"][ASSETS[0]][:1]).shape[1])
    if info["nonneg_readings"]:
        z = info.pop("nonneg_readings")
        info["nonneg_readings_min_median_max"] = [int(min(z)), float(np.median(z)), int(max(z))]
    else:
        info.pop("nonneg_readings")
    return dict((a, leanprep.Tail(p, b0, n)) for a, p in probs.items()), info


def odds_per_coin_trust(G, probs):
    """h133.odds_of, but each coin's card trust is learned on its own graded calls only."""
    cfg, n, lo = G["cfg"], G["n"], G["birth_idx"]
    names = model.VOICE_NAMES
    votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in names])
    out = {}
    for a in ASSETS:
        raw = leanprep.trust_tail({a: probs[a]}, G["y"], G["res"], cfg, lo, n)
        voted = raw * votes
        voted = voted / voted.sum(axis=1, keepdims=True)
        Xa = np.asarray(G["X"][a][lo:n])
        speaks = np.stack([(np.abs(Xa[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v] else np.zeros(n - lo, bool)
                           for v in names], axis=1)
        del Xa
        w = h132.live_weights(voted, speaks, cfg["trust_cap"])
        o = np.full((n, 3), np.nan)
        o[lo:] = model.mix(probs[a].arr, w)
        out[a] = o
    return out


def lead_stats(odds, lo):
    out = {}
    for a in ASSETS:
        lead = (odds[a][lo:, labels.UP] - odds[a][lo:, labels.DOWN]) * 100.0
        ok = np.isfinite(lead)
        out[a] = {"lead_short_pct": float((lead[ok] < 0).mean() * 100), "lead_abs_median_pts": float(np.median(np.abs(lead[ok]))),
                  "lead_at_or_above_bar_pct": float((lead[ok] >= BARS[a]).mean() * 100)}
    return out


def run_books(P, odds, tms, n):
    """The trail Setups book on these odds -> {coin: every trade (both sides), with k_dec = the deciding close's row}."""
    out = {}
    for m in ASSETS:
        tr, _start, delay = h130.book(dict(P, odds={"live": odds}), m, h130.TRAIL, tms, n)
        tr = tr.sort_values("t_in_ms", kind="stable").reset_index(drop=True)
        tr["k_dec"] = tr.i_in.values.astype(int) - 1 - delay
        out[m] = tr
    return out


def lead_series(P, odds, m):
    """The Lead in points on market m exactly as its book reads it (shadows.book_inputs)."""
    o = np.asarray(shadows.book_inputs(dict(P, odds=odds), m)["odds"])
    return (o[:, labels.UP] - o[:, labels.DOWN]) * 100.0


def utc(ms):
    return datetime.fromtimestamp(ms / 1000.0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stat(x):
    """One coin's joined longs: R, halves, holdout, a year, share won, worst fall."""
    sel = {"h1": x.t_in_ms < MID_MS, "h2": x.t_in_ms >= MID_MS, "holdout": x.t_in_ms >= HOLD_MS}
    out = {"n": int(len(x)), "sum_r": float(x.r_mult.sum()), "per_year": float(len(x) / YEARS),
           "r_per_year": float(x.r_mult.sum() / YEARS), "won_pct": float((x.r_mult > 0).mean() * 100) if len(x) else None,
           "worst_fall_r": h126.fall_r(x.t_out_ms.values, x.r_mult.values)}
    for k, s in sel.items():
        out[k] = {"n": int(s.sum()), "sum_r": float(x[s].r_mult.sum())}
    return out


def join_longs(tr, bar, extra=None):
    """H135's convention: long setups whose opening Lead is AT LEAST the bar (and the extra condition, if any)."""
    keep = (tr.side.values == 1) & (tr.lead_dir.values >= bar)
    if extra is not None:
        keep &= np.asarray(extra, bool)
    return tr[keep]


def join_copy(tr, coin, bar, extra=None):
    """The members' paper copy (engine15/members_view.decide: Lead STRICTLY above the bar, longs only, the FORCED skip
    after a losing first stop), as research/build_members_bands.py walks it; `extra` is a candidate's own condition."""
    old = dict(mv.BARS)
    mv.BARS[coin] = float(bar)
    try:
        done, keep = [], np.zeros(len(tr), bool)
        for i, row in enumerate(tr.itertuples()):
            side = "LONG" if row.side == 1 else "SHORT"
            lead = None if pd.isna(row.lead_dir) else float(row.lead_dir) * (1 if side == "LONG" else -1)
            op = utc(row.t_in_ms)
            j, _why = mv.decide(coin, side, op, lead, row.why_in, done[-1] if done else None)
            if j and extra is not None and not bool(extra[i]):
                j = False
            done.append({"symbol": coin, "opened_utc": op, "closed_utc": utc(row.t_out_ms), "r": float(row.r_mult),
                         "why_out": row.why_out, "joined": j})
            keep[i] = j
    finally:
        mv.BARS.clear()
        mv.BARS.update(old)
    return tr[keep]


def cell(books, bars, extra=None):
    """A candidate's row: per coin, H135's convention and the members' paper copy. extra: {coin: bool per trade}."""
    extra = extra or {}
    out = {"bars": dict(bars)}
    for c in ASSETS:
        out[c] = stat(join_longs(books[c], bars[c], extra.get(c)))
        out[c]["copy"] = stat(join_copy(books[c], c, bars[c], extra.get(c)))
    out["both"] = {k: out[BTC][k] + out[ETH][k] for k in ("n", "sum_r")}
    out["both"].update({k: {"n": out[BTC][k]["n"] + out[ETH][k]["n"], "sum_r": out[BTC][k]["sum_r"] + out[ETH][k]["sum_r"]}
                        for k in ("h1", "h2", "holdout")})
    return out


def walk_bars(books):
    """Candidate 1 (h135.walk_bar): per coin the bar 0..8 with the most first-half long R (ties: the lower)."""
    picks, table = {}, {}
    for c in ASSETS:
        L = books[c][books[c].side == 1]
        y = L[L.t_in_ms < MID_MS]
        table[c] = dict(("%g" % b, round(float(y[y.lead_dir >= b].r_mult.sum()), 3)) for b in GRID)
        picks[c] = max(GRID, key=lambda b: (round(float(y[y.lead_dir >= b].r_mult.sum()), 9), -b))
    return picks, table


def matched_bar(old_eth, today_eth):
    """Candidate 2: the bar that the same share of today's first-half ETH long setups reach as reached 3.0 on the old Lead."""
    o = old_eth[(old_eth.side == 1) & (old_eth.t_in_ms < MID_MS)]
    t = today_eth[(today_eth.side == 1) & (today_eth.t_in_ms < MID_MS)]
    q = float((o.lead_dir.values >= BARS[ETH]).mean())
    bar = round(float(np.quantile(t.lead_dir.values, 1.0 - q)), 2)
    return bar, {"q_share_old_first_half": q, "old_first_half_longs": int(len(o)), "today_first_half_longs": int(len(t)),
                 "share_today_at_bar": float((t.lead_dir.values >= bar).mean())}


def choose(cands, old):
    """The registered choice, first half only. -> (winner key or None, per-candidate notes)."""
    notes, elig = {}, []
    for key, num, _name, _kind, engine in CANDS:
        c = cands[key]
        why = []
        for coin in ASSETS:
            if c[coin]["h1"]["sum_r"] < old[coin]["h1"]["sum_r"]:
                why.append("%s first half %+.1fR below OLD's %+.1fR" % (coin[:3], c[coin]["h1"]["sum_r"], old[coin]["h1"]["sum_r"]))
            if c[coin]["h1"]["n"] < 0.5 * old[coin]["h1"]["n"]:
                why.append("%s first-half joins %d under half of OLD's %d" % (coin[:3], c[coin]["h1"]["n"], old[coin]["h1"]["n"]))
        notes[key] = {"eligible": not why, "why_not": why, "h1_both_r": c["both"]["h1"]["sum_r"], "engine_change": engine}
        if not why:
            elig.append((key, num, engine, c["both"]["h1"]["sum_r"]))
    if not elig:
        return None, notes, "no candidate is eligible on the first half"
    rank = lambda z: max(z, key=lambda e: (round(e[3], 9), -e[1]))        # noqa: E731
    small = [e for e in elig if not e[2]]
    big = [e for e in elig if e[2]]
    if small and big:
        bs, bb = rank(small), rank(big)
        if bb[3] > bs[3] + ENGINE_MARGIN:
            return bb[0], notes, "engine change %s leads the best bar/join candidate %s by %.1fR in the first half (more than %.1fR)" % (
                bb[0], bs[0], bb[3] - bs[3], ENGINE_MARGIN)
        return bs[0], notes, "best eligible bar/join candidate; the best engine change (%s) is not more than %.1fR ahead (%+.1fR)" % (
            bb[0], ENGINE_MARGIN, bb[3] - bs[3])
    w = rank(small or big)
    return w[0], notes, "the most first-half R among the eligible (%s only)" % ("bar/join candidates" if small else "engine changes")


def grade(w, old, today):
    """The five registered points for the winner. -> (points {name: {pass, detail}}, all pass?)."""
    P = {}
    P["1_whole_span_49R"] = {"pass": all(w[c]["sum_r"] >= TARGET[c] for c in ASSETS),
                             "detail": dict((c, {"r": w[c]["sum_r"], "needs": TARGET[c]}) for c in ASSETS)}
    P["2_both_halves_at_or_above_old"] = {
        "pass": all(w[c][h]["sum_r"] >= old[c][h]["sum_r"] for c in ASSETS for h in ("h1", "h2")),
        "detail": dict((c, dict((h, {"r": w[c][h]["sum_r"], "old": old[c][h]["sum_r"]}) for h in ("h1", "h2"))) for c in ASSETS)}
    P["3_holdout_not_below_old"] = {
        "pass": all(w[c]["holdout"]["sum_r"] >= old[c]["holdout"]["sum_r"] for c in ASSETS)
        and w[BTC]["holdout"]["sum_r"] >= today[BTC]["holdout"]["sum_r"] - BTC_HOLD_SLACK,
        "detail": dict((c, {"r": w[c]["holdout"]["sum_r"], "n": w[c]["holdout"]["n"], "old": old[c]["holdout"]["sum_r"],
                            "today": today[c]["holdout"]["sum_r"]}) for c in ASSETS)}
    P["4_worst_fall_within_2R_of_old"] = {
        "pass": all(w[c]["worst_fall_r"] >= old[c]["worst_fall_r"] - FALL_SLACK for c in ASSETS),
        "detail": dict((c, {"fall": w[c]["worst_fall_r"], "old": old[c]["worst_fall_r"]}) for c in ASSETS)}
    P["5_members_copy_not_below_old"] = {
        "pass": all(w[c]["copy"]["sum_r"] >= old[c]["copy"]["sum_r"] for c in ASSETS),
        "detail": dict((c, {"r": w[c]["copy"]["sum_r"], "n": w[c]["copy"]["n"], "old": old[c]["copy"]["sum_r"],
                            "old_n": old[c]["copy"]["n"]}) for c in ASSETS)}
    for v in P.values():
        v["pass"] = bool(v["pass"])
    return P, all(v["pass"] for v in P.values())


def line(name, c):
    f = lambda z: "%4d %+6.1fR (h1 %+6.1f, h2 %+6.1f, holdout %+5.1f on %2d; %3.0f/yr, won %2.0f%%, fall %5.1fR; copy %+6.1fR on %d)" % (  # noqa
        z["n"], z["sum_r"], z["h1"]["sum_r"], z["h2"]["sum_r"], z["holdout"]["sum_r"], z["holdout"]["n"], z["per_year"],
        z["won_pct"] or 0, z["worst_fall_r"], z["copy"]["sum_r"], z["copy"]["n"])
    return "%-32s bars %s\n      BTC %s\n      ETH %s" % (name, c["bars"], f(c[BTC]), f(c[ETH]))


def report(res):
    """report.md from the result (plain words; numbers only from res)."""
    def row(label, c):
        out = []
        for coin in ASSETS:
            z = c[coin]
            out.append("| %s | %s | %g | %d | %+.1f | %+.1f | %+.1f | %+.1f (%d) | %.0f | %.0f%% | %.1f | %+.1f (%d) |" % (
                label, coin[:3], c["bars"][coin], z["n"], z["sum_r"], z["h1"]["sum_r"], z["h2"]["sum_r"],
                z["holdout"]["sum_r"], z["holdout"]["n"], z["per_year"], z["won_pct"] or 0, z["worst_fall_r"],
                z["copy"]["sum_r"], z["copy"]["n"]))
        return out
    L = ["# H151: a better helper for the members' longs (BTC and ETH both at 49R on the centred Lead?)", "",
         "Registered 8 Dec 2026, 12:16 UTC, before any number (research/HYPOTHESES.md). History only, to %s; long setups of "
         "the trail Setups book, each in its own R (costs in), joined when the opening Lead is at least the bar; \"copy\" is "
         "the members' paper copy (strictly above, FORCED skip). Not a proven edge. Nothing live changes." % res["end"], "",
         "**Verdict: \"%s\".** %s" % (res["verdict"], res["verdict_why"]), "",
         "| rule | coin | bar | longs | R | first half | second half | holdout (n) | a year | won | worst fall | copy R (n) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    L += row("OLD (old Lead)", res["reference"]["old"]) + row("TODAY (centred Lead)", res["reference"]["today"])
    for key, num, name, kind, _e in CANDS:
        L += row("%d. %s [%s]" % (num, name, kind), res["candidates"][key])
    L += ["", "## The choice (first half only)", ""]
    for key, num, name, _k, _e in CANDS:
        nt = res["choice"]["notes"][key]
        L.append("- %d. %s: first half, both coins %+.1fR; %s" % (num, name, nt["h1_both_r"],
                                                               "eligible" if nt["eligible"] else "not eligible (%s)" % "; ".join(nt["why_not"])))
    L += ["", "Chosen: **%s**. %s" % (res["choice"]["winner"] or "none", res["choice"]["why"]), ""]
    if res.get("points"):
        L += ["## The five points for the chosen candidate", ""]
        for k, v in res["points"].items():
            L.append("- %s: **%s** %s" % (k, "PASS" if v["pass"] else "FAIL", json.dumps(v["detail"], default=lambda x: round(float(x), 2))))
        L.append("")
    L += ["## Notes", "", "- Candidate 1 picks %s (first-half table in result.json)." % res["candidates"]["c1_walk_bar"]["bars"],
          "- Candidate 2's ETH bar: %s (%s)." % (res["candidates"]["c2_eth_matched_bar"]["bars"][ETH], json.dumps(res["c2_detail"])),
          "- H134 btc_only (quoted, not rerun): BTC +37.9R, ETH +35.6R.",
          "- Run: %s." % res.get("run_note", "")]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    t0 = time.time()
    G = h133.load_group("crypto", ASSETS, h126.END)
    n, lo = G["n"], G["birth_idx"]
    tms = np.asarray(data.to_ms(G["times"]), dtype=np.int64)
    probs, models, frep = leanprep.walk_forward_cached(G["X"], G["ready"], G["y"], G["cfg"], G["birth_idx"], G["floor"],
                                                       n, os.path.join(a.fits_dir, "crypto"))
    del probs
    gc.collect()
    say("crypto: %d sessions; %d refits, %d from the cache (%.0fs)" % (n, frep["refits"], frep["reused"], time.time() - t0))
    P = {"cfg": G["cfg"], "assets": ASSETS, "times": G["times"], "ev": G["ev"], "px": G["px"], "y": G["y"],
         "res": G["res"], "birth_idx": G["birth_idx"]}

    # ---- the six Leads and their books
    RUNS = (("old", "old", False), ("today", "pooled", False), ("c5_centring_per_coin", "per_coin", False),
            ("c6_trust_per_coin", "pooled", True), ("c7_centring_and_trust_per_coin", "per_coin", True),
            ("c8_centre_nonneg_only", "nonneg", False))
    books, odds_keep, info = {}, {}, {}
    for name, mode, own_trust in RUNS:
        t1 = time.time()
        pr, inf = probs_variant(G, models, mode)
        if own_trust:
            odds = odds_per_coin_trust(G, pr)
        else:
            odds, _st = h133.odds_of(G, pr)
        del pr
        gc.collect()
        books[name] = run_books(P, odds, tms, n)
        info[name] = dict(inf, lead=lead_stats(odds, lo))
        for m in ASSETS:
            books[name][m].to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (name, m)), index=False)
        if name in ("old", "today"):
            odds_keep[name] = odds
        del odds
        gc.collect()
        say("   %s: books done (%.0fs) %s" % (name, time.time() - t1, json.dumps(info[name]["lead"], default=lambda x: round(x, 2))))

    old = cell(books["old"], BARS)
    today = cell(books["today"], BARS)
    for nm, c in (("old", old), ("today", today)):                       # the registered reproduction checks
        for coin in ASSETS:
            en, er = EXPECT[nm][coin]
            if c[coin]["n"] != en or round(c[coin]["sum_r"], 1) != er:
                raise RuntimeError("%s %s does not reproduce: %d %+.2fR, expected %d %+.1fR" % (nm, coin, c[coin]["n"], c[coin]["sum_r"], en, er))
    say("reproduces H134/H135: OLD BTC 197 +37.5R, ETH 299 +49.1R; TODAY BTC 231 +49.3R, ETH 358 +23.2R")

    # ---- the candidates
    cands = {}
    T = books["today"]
    picks, table = walk_bars(T)
    cands["c1_walk_bar"] = cell(T, picks)
    bar2, det2 = matched_bar(books["old"][ETH], T[ETH])
    cands["c2_eth_matched_bar"] = cell(T, {BTC: BARS[BTC], ETH: bar2})
    kd = T[ETH].k_dec.values.astype(int)
    btc_lead = lead_series(P, odds_keep["today"], BTC)[kd]
    eth_old_lead = lead_series(P, odds_keep["old"], ETH)[kd]
    eth_today_lead = lead_series(P, odds_keep["today"], ETH)[kd]
    if not np.allclose(eth_today_lead * T[ETH].side.values, T[ETH].lead_dir.values, equal_nan=True):
        raise RuntimeError("the deciding-close row does not give back the book's own opening Lead")
    cands["c3_btc_agrees"] = cell(T, BARS, {ETH: btc_lead > 0})
    cands["c4_both_leads"] = cell(T, BARS, {ETH: eth_old_lead >= BARS[ETH]})
    for name in ("c5_centring_per_coin", "c6_trust_per_coin", "c7_centring_and_trust_per_coin", "c8_centre_nonneg_only"):
        cands[name] = cell(books[name], BARS)

    say(line("OLD (old Lead)", old))
    say(line("TODAY (centred Lead)", today))
    for key, num, name, kind, _e in CANDS:
        say(line("%d. %s" % (num, key), cands[key]) + "\n      [%s]" % kind)

    winner, notes, why = choose(cands, old)
    res = {"end": h126.END, "registered": "08 Dec 2026, 12:16 UTC", "targets": TARGET, "reference": {"old": old, "today": today},
           "candidates": cands, "candidate_kinds": dict((k, kind) for k, _n, _nm, kind, _e in CANDS),
           "c1_first_half_table": table, "c2_detail": det2, "lead_info": info,
           "c3_c4_share_of_eth_3_longs_kept_pct": {
               "c3": float(100.0 * cands["c3_btc_agrees"][ETH]["n"] / max(1, today[ETH]["n"])),
               "c4": float(100.0 * cands["c4_both_leads"][ETH]["n"] / max(1, today[ETH]["n"]))},
           "choice": {"winner": winner, "why": why, "notes": notes},
           "h134_btc_only_quoted": "BTC +37.9R, ETH +35.6R (not rerun; already known to miss)",
           "fits": {"refits": frep["refits"], "reused": frep["reused"]}}
    if winner is None:
        res["points"], res["verdict"] = None, "not shown"
        res["verdict_why"] = "No candidate is eligible on the first half (each coin at or above the old Lead's first-half R, with at least half its joins), so none is graded."
    else:
        pts, ok = grade(cands[winner], old, today)
        res["points"] = pts
        res["verdict"] = "passes on history" if ok else "not shown"
        failed = [k for k, v in pts.items() if not v["pass"]]
        res["verdict_why"] = ("The chosen candidate %s holds all five points. On history only, not a proven edge." % winner) if ok else (
            "The chosen candidate %s fails: %s." % (winner, ", ".join(failed)))
        for k, v in pts.items():
            say("   %s: %s %s" % (k, "PASS" if v["pass"] else "FAIL", json.dumps(v["detail"], default=lambda x: round(float(x), 2))))
    for key, _n, _nm, _k, _e in CANDS:
        nt = notes[key]
        say("   choice %s: h1 both %+.1fR %s" % (key, nt["h1_both_r"], "eligible" if nt["eligible"] else "NOT eligible: " + "; ".join(nt["why_not"])))
    res["run_seconds"] = round(time.time() - t0, 1)
    res["run_note"] = "server, nice 19, %.0f s; %d refits, %d from the cache" % (res["run_seconds"], frep["refits"], frep["reused"])
    res["done"] = True
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1, default=float)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report(res))
    say("CHOSEN %s (%s)" % (winner, why))
    say("VERDICT %s. %s" % (res["verdict"], res["verdict_why"]))
    say("done (%.0fs)" % (time.time() - t0))


if __name__ == "__main__":
    main()
