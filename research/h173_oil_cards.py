# -*- coding: utf-8 -*-
"""H173 (registered 12 Dec 2026, 07:30 UTC, commit d30e4f6, before this file): which cards push WTI and Brent the wrong
way, live and in history, and does the centred Lead (H133's change) help on energy? Research only: reads bars, source
files and the slim cut of the live journal; writes research/out/h173_oil_cards/ and a scratch folder under data/.

    py -3 -X utf8 research/h173_oil_cards.py build      # the energy readings (engine code) -> data/evcache/energy
    py -3 -X utf8 research/h173_oil_cards.py fits       # the weekly refits, both Leads, both books -> data/h173/
    py -3 -X utf8 research/h173_oil_cards.py check      # the rebuild against H133's energy figures (before any reading)
    py -3 -X utf8 research/h173_oil_cards.py report     # part 1, part 2 -> research/out/h173_oil_cards/

The box's reading cache is not on the laptop: `build` rebuilds the energy group's with evcache.update (the engine's own
code) from the bars and source files of a server backup unpacked into data/.
"""
import gc
import gzip
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

GROUP, ASSETS = "energy", ["WTI", "BRENT"]
SCRATCH = os.path.join(ROOT, "data", "h173")
OUT = os.path.join(ROOT, "research", "out", "h173_oil_cards")
SLIM = os.path.join(ROOT, "research", "out", "weekly_miss_20261212", "slim.jsonl.gz")
H133 = os.path.join(ROOT, "research", "out", "h133_centred_prior", "result.json")
MID, FWD = "2023-06-08", "2026-11-10"          # first half | second half | forward days (registered)
FWD_CUT = "2026-11-26"                         # the two halves of the forward days (11-25 Nov, 26 Nov - 11 Dec)
SEED, DRAWS = 173, 2000
VARIANTS = ("asis", "centred")
# the rebuild check's limits, written before the rebuild was compared: right rates by half within 0.25 points of H133's,
# setups within 2%, summed R by half within 10R
TOL_RATE, TOL_N, TOL_R = 0.25, 0.02, 10.0
say = lambda s: print(time.strftime("%H:%M:%S"), s, flush=True)       # noqa: E731


def build():
    from engine15 import data, evcache, livefeeds
    from engine15.config import CFG, voting_for
    os.makedirs(SCRATCH, exist_ok=True)
    bars = dict((a, data.load(a)) for a in ASSETS)
    live = dict((a, livefeeds.load_live(a)) for a in ASSETS)
    funding = dict((a, None) for a in ASSETS)
    cfg = dict(CFG, assets=tuple(ASSETS), birth=CFG["birth"], voting=voting_for(GROUP))
    say("bars: %s" % dict((a, (len(b), str(b.index[0]), str(b.index[-1]))) for a, b in bars.items()))
    t0 = time.time()
    stores, common, rep = evcache.update(GROUP, bars, funding, live, cfg, log=say)
    say("evidence store: %s (%.0fs)" % (rep, time.time() - t0))
    for st in stores.values():
        st.close()


# ------------------------------------------------------------------------------------------------ the replay
def load_group():
    """h133.load_group on every stored session, the feature matrix left on disk (this laptop has little memory)."""
    from engine15 import data, evcache, labels
    from engine15.config import CFG, voting_for
    stores = {}
    for a in ASSETS:
        st = evcache.AssetStore(os.path.join(evcache.CACHE_DIR, GROUP, a))
        if not st.load():
            raise RuntimeError("no evidence store for %s" % a)
        stores[a] = st
    ms = stores[ASSETS[0]].times_ms()
    if not np.array_equal(ms, stores[ASSETS[1]].times_ms()):
        raise RuntimeError("the two stores disagree on rows")
    times = pd.DatetimeIndex(pd.to_datetime(ms, unit="ms", utc=True))
    n = len(times)
    cfg = dict(CFG, assets=tuple(ASSETS), birth=CFG["birth"], voting=voting_for(GROUP))
    if GROUP in CFG.get("group_horizon", {}):
        cfg["horizon"] = CFG["group_horizon"][GROUP]
    G = {"cfg": cfg, "assets": list(ASSETS), "times": times, "n": n, "ev": {}, "X": {}, "ready": {}, "y": {}, "res": {},
         "px": {}}
    for a in ASSETS:
        G["ev"][a] = stores[a].frame(times)
        G["X"][a] = stores[a].X()
        G["ready"][a] = stores[a].ready()
        b = data.load(a).reindex(times)
        if b["close"].isna().any():
            raise RuntimeError("%s: stored sessions without a bar" % a)
        px = G["px"][a] = dict((k, b[k].values.astype(float)) for k in ("open", "high", "low", "close"))
        unit = (cfg["barrier_atr"] * G["ev"][a]["atr1h"]).values
        G["y"][a], G["res"][a] = labels.triple_barrier(px["open"], px["high"], px["low"], unit, cfg["horizon"])
    G["birth_idx"] = int(times.searchsorted(pd.Timestamp(cfg["birth"], tz="UTC")))
    f = int(times.searchsorted(pd.Timestamp(cfg.get("train_floor", cfg["birth"]), tz="UTC")))
    G["floor"] = min(f, G["birth_idx"])
    return G


def speaks_of(G):
    """Which cards have anything to say at each session (any reading that is not zero), read in pieces."""
    from engine15 import model
    lo, n = G["birth_idx"], G["n"]
    out = {}
    for a in ASSETS:
        s = np.zeros((n - lo, len(model.VOICE_NAMES)), bool)
        for i in range(lo, n, 8000):
            x = np.asarray(G["X"][a][i:min(i + 8000, n)])
            for j, v in enumerate(model.VOICE_NAMES):
                if model._COLS[v]:
                    s[i - lo:i - lo + len(x), j] = np.abs(x[:, model._COLS[v]]).sum(axis=1) > 0
        out[a] = s
    return out


def fits():
    from engine15 import labels, leanprep, model
    import h132_learned_spread as h132
    os.makedirs(SCRATCH, exist_ok=True)
    G = load_group()
    n, lo, cfg = G["n"], G["birth_idx"], G["cfg"]
    names = model.VOICE_NAMES
    say("%d sessions %s .. %s, birth row %d, voting %s" % (n, G["times"][0], G["times"][-1], lo, (cfg["voting"],)))
    speaks = speaks_of(G)
    say("speaks done")
    votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in names])
    keep = {"ms": np.asarray(G["times"].as_unit("ms").asi8, np.int64), "lo": lo, "names": np.array(names)}
    for a in ASSETS:
        keep.update({"y_" + a: G["y"][a], "res_" + a: G["res"][a], "close_" + a: G["px"][a]["close"],
                     "speaks_" + a: speaks[a]})
    np.savez(os.path.join(SCRATCH, "base.npz"), **keep)
    fdir = os.path.join(SCRATCH, "fits")
    for v in VARIANTS:
        t0 = time.time()
        probs, models, rep = leanprep.walk_forward_cached(
            G["X"], G["ready"], G["y"], dict(cfg, centred_prior=(v == "centred")), lo, G["floor"], n, fdir)
        say("%s: %s (%.0fs)" % (v, rep, time.time() - t0))
        raw = leanprep.trust_tail(probs, G["y"], G["res"], cfg, lo, n)
        voted = raw * votes
        voted = voted / voted.sum(axis=1, keepdims=True)
        out = {"voted": voted.astype(np.float32)}
        for a in ASSETS:
            w = h132.live_weights(voted, speaks[a], cfg["trust_cap"])
            out["odds_" + a] = model.mix(probs[a].arr, w)
            out["w_" + a] = w.astype(np.float32)
            out["up_" + a] = probs[a].arr[:, :, labels.UP].astype(np.float32)
            out["dn_" + a] = probs[a].arr[:, :, labels.DOWN].astype(np.float32)
        # the two intercepts' gap at each refit: 0 as it is (even_prior), minus the standing part when centred
        out["refit_row"] = np.array([m[0] for m in models])
        out["gap"] = np.array([[float(m[1][x][0, 0] - m[1][x][1, 0]) for x in names] for m in models])
        np.savez(os.path.join(SCRATCH, "lead_%s.npz" % v), **out)
        del probs, models, raw, voted, out
        gc.collect()
        say("%s saved" % v)
    books(G)


def books(G=None):
    """The trail Setups book per market on each Lead (h130.book: H133's book), whole span and H133's span."""
    import h126_bounce_add as h126
    import h130_metals_members as h130
    from engine15 import data
    G = G or load_group()
    n133 = int(G["times"].searchsorted(pd.Timestamp(h126.END, tz="UTC"), side="right"))
    tms = np.asarray(data.to_ms(G["times"]), dtype=np.int64)
    for v in VARIANTS:
        z = np.load(os.path.join(SCRATCH, "lead_%s.npz" % v))
        odds = {}
        for a in ASSETS:
            o = np.full((G["n"], 3), np.nan)
            o[G["birth_idx"]:] = z["odds_" + a]
            odds[a] = o
        for tag, n in (("full", G["n"]), ("h133", n133)):
            for a in ASSETS:
                P = {"cfg": G["cfg"], "assets": ASSETS, "times": G["times"][:n], "birth_idx": G["birth_idx"],
                     "ev": {a: G["ev"][a].iloc[:n]}, "px": {a: dict((k, x[:n]) for k, x in G["px"][a].items())},
                     "y": {a: G["y"][a][:n]}, "res": {a: G["res"][a][:n]}, "odds": {"live": {a: odds[a][:n]}}}
                tr, _s, _d = h130.book(P, a, h130.TRAIL, tms[:n], n)
                tr.to_csv(os.path.join(SCRATCH, "trades_%s_%s_%s.csv" % (tag, v, a)), index=False)
                say("book %s %s %s: %d setups" % (tag, v, a, len(tr)))


# ------------------------------------------------------------------------------------------------ reading it
class Calls:
    """Both Leads, every card's own odds and the grades, from the birth row on, WTI and Brent."""

    def __init__(self):
        b = np.load(os.path.join(SCRATCH, "base.npz"))
        self.lo, self.names = int(b["lo"]), [str(x) for x in b["names"]]
        self.ms_all = b["ms"]
        self.ms = b["ms"][self.lo:]
        self.n = len(self.ms)
        self.t = pd.to_datetime(self.ms, unit="ms", utc=True)
        self.lead, self.Z = dict((v, {}) for v in VARIANTS), {}
        for v in VARIANTS:
            z = np.load(os.path.join(SCRATCH, "lead_%s.npz" % v))
            self.Z[v] = dict((k, z[k]) for k in z.files)
            for a in ASSETS:
                o = self.Z[v]["odds_" + a]
                self.lead[v][a] = (o[:, 1] - o[:, 2]) * 100.0
        self.y, self.grade_row, self.known, self.s96, self.sw, self.sw96, self.speaks = {}, {}, {}, {}, {}, {}, {}
        for a in ASSETS:
            y, res, c = b["y_" + a][self.lo:], b["res_" + a][self.lo:], b["close_" + a][self.lo:]
            k = np.arange(self.n)
            self.y[a] = y
            self.grade_row[a] = np.minimum(k + res, self.n - 1)
            self.known[a] = (y > 0) & (k + res < self.n)
            s = np.zeros(self.n)
            s[:-96] = np.sign(c[96:] - c[:-96])
            self.s96[a] = s
            near = near_rows(a, self.t)
            self.sw[a] = near | near[self.grade_row[a]]
            self.sw96[a] = near | near[np.minimum(k + 96, self.n - 1)]
            self.speaks[a] = b["speaks_" + a]
        mid, fwd = (pd.Timestamp(x, tz="UTC") for x in (MID, FWD))
        self.seg = {"h1": np.asarray(self.t < mid), "h2": np.asarray((self.t >= mid) & (self.t < fwd)),
                    "fwd": np.asarray(self.t >= fwd)}
        day = self.ms // 86400000
        self.week, self.day = (day + 3) // 7, day                    # 1 Jan 1970 was a Thursday: weeks start on Monday


def near_rows(asset, t):
    """rolls.near_switch per bar (it depends on the New York date only)."""
    from engine15 import rolls
    d = pd.Series(t.tz_convert("America/New_York").date)
    m = dict((x, rolls.near_switch(asset, pd.Timestamp(x, tz="America/New_York") + pd.Timedelta(hours=12)))
             for x in d.unique())
    return d.map(m).values.astype(bool)


def ratio(num, den, clus, rng=None):
    """100 x sum(num) / sum(den) with a 90% range over whole clusters (weeks or days). -> {pct, lo, hi, n, clusters}"""
    den = np.asarray(den, float)
    N = den.sum()
    if not N:
        return {"pct": None, "lo": None, "hi": None, "n": 0, "clusters": 0}
    u, ix = np.unique(np.asarray(clus), return_inverse=True)
    a, b = np.bincount(ix, np.asarray(num, float)), np.bincount(ix, den)
    has = b > 0
    a, b = a[has], b[has]
    rng = np.random.default_rng(SEED)
    k = rng.integers(0, len(a), size=(DRAWS, len(a)))
    r = 100.0 * a[k].sum(axis=1) / b[k].sum(axis=1)
    return {"pct": float(100.0 * a.sum() / N), "lo": float(np.percentile(r, 5)), "hi": float(np.percentile(r, 95)),
            "n": int(N), "clusters": int(len(a))}


def right_rate(C, sig, seg, markets=ASSETS, how="barrier", switches="out", side=0, mask=None):
    """The right rate of a signed signal {asset: array}: graded by the barrier (decided calls) or by the sign of the
    move 96 bars later; calls near a contract switch out unless switches == "in"; side 1 / -1: that side's calls only."""
    num, den, cl = [], [], []
    for a in markets:
        s = sig[a]
        if how == "barrier":
            want = np.where(C.y[a] == 1, 1.0, -1.0)
            ok = C.known[a].copy()
            near = C.sw[a]
        else:
            want = C.s96[a]
            ok = want != 0
            near = C.sw96[a]
        ok &= np.isfinite(s) & (np.abs(s) > 1e-9) & C.seg[seg]
        if mask is not None:
            ok &= mask[a]
        if switches == "out":
            ok &= ~near
        if side:
            ok &= np.sign(s) == side
        num.append((np.sign(s) == want)[ok])
        den.append(np.ones(ok.sum()))
        cl.append((C.day if seg.startswith("fwd") else C.week)[ok])
    return ratio(np.concatenate(num), np.concatenate(den), np.concatenate(cl))


def check():
    """The rebuild against H133's energy figures, to 2026-11-30 23:45, H133's own grading (switches left in)."""
    C = Calls()
    h = json.load(open(H133))
    old = h["groups"]["energy"]["variants"]
    end = pd.Timestamp(h["end"], tz="UTC")
    n = int(C.t.searchsorted(end, side="right"))
    res, ok_all = {}, True
    for v, hv in (("asis", "live"), ("centred", "centred")):
        num = dict((k, [0, 0]) for k in ("h1", "h2"))
        for a in ASSETS:
            s = C.lead[v][a][:n]
            r = C.grade_row[a][:n]
            ok = np.isfinite(s) & (s != 0) & C.known[a][:n] & (r < n)
            hit = np.sign(s) == np.where(C.y[a][:n] == 1, 1, -1)
            for k, sel in (("h1", C.seg["h1"][:n]), ("h2", ~C.seg["h1"][:n])):
                num[k][0] += int(hit[ok & sel].sum())
                num[k][1] += int((ok & sel).sum())
        T = pd.concat([pd.read_csv(os.path.join(SCRATCH, "trades_h133_%s_%s.csv" % (v, a))) for a in ASSETS])
        first = T.t_in_ms < pd.Timestamp(MID, tz="UTC").value // 10 ** 6
        for k, sel in (("h1", first), ("h2", ~first)):
            o, e = old[hv]["all_hit"][k], old[hv]["every_setup"][k]
            row = {"rate": 100.0 * num[k][0] / num[k][1], "rate_h133": o["hit_pct"], "calls": num[k][1],
                   "calls_h133": o["calls"], "setups": int(sel.sum()), "setups_h133": e["n"],
                   "sum_r": float(T[sel].r_mult.sum()), "sum_r_h133": e["sum_r"]}
            row["ok"] = bool(abs(row["rate"] - row["rate_h133"]) <= TOL_RATE and
                             abs(row["setups"] / e["n"] - 1) <= TOL_N and abs(row["sum_r"] - e["sum_r"]) <= TOL_R)
            ok_all &= row["ok"]
            res["%s_%s" % (v, k)] = row
            say("%s %s %s" % (v, k, row))
    res["passes"] = bool(ok_all)
    say("the rebuild matches H133: %s" % ok_all)
    json.dump(res, open(os.path.join(SCRATCH, "check.json"), "w"), indent=1)
    return res


SEGS = (("h1", "first half"), ("h2", "second half"), ("fwd", "forward days"))


def slim_rows():
    """The published calls of WTI and Brent -> {asset: [entry]}, oldest first."""
    R = dict((a, []) for a in ASSETS)
    for line in gzip.open(SLIM, "rt", encoding="utf-8"):
        e = json.loads(line)
        if e["a"] in R:
            R[e["a"]].append(e)
    for a in ASSETS:
        R[a].sort(key=lambda e: e["t"])
    return R


def live_part(C):
    """Part 1, the calls as published. The cards' own odds are stored to three decimals: a lean under 0.1 point is 0."""
    R, out = slim_rows(), {"shift_min": {}, "price_match_pct": {}, "rows": {}, "cards": {}}
    close = np.load(os.path.join(SCRATCH, "base.npz"))
    full = dict((a, {}) for a in ASSETS)
    cards = sorted(set(k for a in ASSETS for e in R[a] for k, x in e["v"].items() if x[1]))
    pub = dict((a, np.full(C.n, np.nan)) for a in ASSETS)                         # the published Lead on the replay's rows
    LN, PU, TR = ({k: dict((a, np.full(C.n, np.nan)) for a in ASSETS) for k in cards} for _ in range(3))
    for a in ASSETS:
        c = close["close_" + a][C.lo:]
        t = np.array([pd.Timestamp(e["t"], tz="UTC").value // 10 ** 6 for e in R[a]], np.int64)
        px = np.array([e["p"] for e in R[a]])
        best = None
        for sh in (0, 15, 30):                                                  # the bar's open time, or its close
            ix = np.searchsorted(C.ms, t - sh * 60000)
            ok = (ix < C.n) & (C.ms[np.minimum(ix, C.n - 1)] == t - sh * 60000)
            m = float((ok & (np.abs(c[np.minimum(ix, C.n - 1)] - px) <= 2e-4 * px)).mean())
            if best is None or m > best[0]:
                best = (m, sh, ix, ok)
        out["shift_min"][a], out["price_match_pct"][a] = best[1], 100.0 * best[0]
        out["rows"][a] = [len(t), int(best[3].sum()), R[a][0]["t"], R[a][-1]["t"]]
        for e, i, ok in zip(R[a], best[2], best[3]):
            if not ok:
                continue
            pub[a][i] = (e["o"][0] - e["o"][1]) * 100.0
            for k in cards:
                x = e["v"].get(k)
                if x:
                    PU[k][a][i], TR[k][a][i], LN[k][a][i] = x[0], x[1], (x[2] - x[3]) * 100.0
        full[a] = best
    C.seg["fwd_a"] = C.seg["fwd"] & np.asarray(C.t < pd.Timestamp(FWD_CUT, tz="UTC"))
    C.seg["fwd_b"] = C.seg["fwd"] & ~C.seg["fwd_a"]
    weeks = sorted(set(C.week[C.seg["fwd"]]))
    for w in weeks:
        C.seg["fwd_w%d" % w] = C.seg["fwd"] & (C.week == w)
    out["weeks"] = dict(("fwd_w%d" % w, str(pd.Timestamp((int(w) * 7 - 3) * 86400000, unit="ms").date())) for w in weeks)
    cells = ["fwd", "fwd_a", "fwd_b"] + ["fwd_w%d" % w for w in weeks]

    def cell(sig, pull, trust):
        d = {}
        for mk, ms in (("both", ASSETS),) + tuple((a, [a]) for a in ASSETS):
            j = lambda x: np.concatenate([x[a][np.isfinite(x[a])] for a in ms])            # noqa: E731
            ln = j(sig)
            d[mk] = {"steps": int(len(ln)), "lean_mean": float(ln.mean()), "up_pct": float((ln > 1e-9).mean() * 100),
                     "down_pct": float((ln < -1e-9).mean() * 100),
                     "right": dict((s, right_rate(C, sig, s, ms)) for s in (cells if mk == "both" else cells[:3])),
                     "right_switch_in": right_rate(C, sig, "fwd", ms, switches="in"),
                     "right_96": right_rate(C, sig, "fwd", ms, how="sign96")}
            if pull is not None:
                pu, tr = j(pull), j(trust)
                d[mk].update({"pull_mean": float(pu.mean()), "pull_up_pct": float((pu > 0).mean() * 100),
                              "pull_down_pct": float((pu < 0).mean() * 100), "trust_mean": float(tr.mean())})
        return d
    for k in cards:
        out["cards"][k] = cell(LN[k], PU[k], TR[k])
    out["lead"] = cell(pub, None, None)
    for side, nm in ((1, "up_calls"), (-1, "down_calls")):
        out["lead"][nm] = dict((s, right_rate(C, pub, s, side=side)) for s in cells)
    both = np.concatenate([np.stack([pub[a], C.lead["asis"][a]], 1)[np.isfinite(pub[a]) & np.isfinite(C.lead["asis"][a])]
                           for a in ASSETS])
    out["published_vs_replay"] = {"corr": float(np.corrcoef(both.T)[0, 1]), "mean_published": float(both[:, 0].mean()),
                                  "mean_replay": float(both[:, 1].mean()),
                                  "same_sign_pct": float((np.sign(both[:, 0]) == np.sign(both[:, 1])).mean() * 100)}
    # the page's own sum (export._learning: the last 30 x 96 and 7 x 96 stored sessions, switches left in)
    for nm, k in (("last_30_days", 2880), ("last_7_days", 672)):
        C.seg["fwd_x"] = np.arange(C.n) >= C.n - k
        out[nm] = {"replay": right_rate(C, C.lead["asis"], "fwd_x", switches="in"),
                   "published": right_rate(C, pub, "fwd_x", switches="in")}
    # added after the first run (description only): how much of the page's "30 days" is older than the first oil call
    first = C.t >= pd.Timestamp(min(R[a][0]["t"] for a in ASSETS), tz="UTC")
    win = np.arange(C.n) >= C.n - 2880
    C.seg["fwd_old"], C.seg["fwd_new"] = win & ~np.asarray(first), win & np.asarray(first)
    out["page_window"] = {"starts": str(C.t[-2880]), "starts_7_days": str(C.t[-672]),
                          "before_the_first_oil_call": right_rate(C, C.lead["asis"], "fwd_old", switches="in"),
                          "since_the_first_oil_call": right_rate(C, C.lead["asis"], "fwd_new", switches="in")}
    return out, pub


def lead_without(C, a, card, names):
    """The Lead as it is with one card taken out of the mix, the trust not relearned (the live mixing rule)."""
    import h132_learned_spread as h132
    from engine15.config import CFG
    z = C.Z["asis"]
    cols = [C.names.index(x) for x in names]
    v = z["voted"][:, cols].astype(float).copy()
    if card is not None:
        v[:, names.index(card)] = 0.0
    v = v / v.sum(axis=1, keepdims=True)
    w = h132.live_weights(v, C.speaks[a][:, cols], CFG["trust_cap"])
    return (w * (z["up_" + a][:, cols].astype(float) - z["dn_" + a][:, cols])).sum(axis=1) * 100.0


def paired(C, new, old, seg, markets=ASSETS, how="barrier", switches="out"):
    """Right rate of two Leads on the SAME calls (both with a side) and the difference new minus old, whole clusters."""
    num, o_, n_, cl = [], [], [], []
    for a in markets:
        want = np.where(C.y[a] == 1, 1.0, -1.0) if how == "barrier" else C.s96[a]
        ok = (C.known[a] if how == "barrier" else want != 0) & C.seg[seg]
        if switches == "out":
            ok = ok & ~(C.sw[a] if how == "barrier" else C.sw96[a])
        ok = ok & np.isfinite(new[a]) & np.isfinite(old[a]) & (np.abs(new[a]) > 1e-9) & (np.abs(old[a]) > 1e-9)
        p, q = (np.sign(new[a]) == want)[ok].astype(float), (np.sign(old[a]) == want)[ok].astype(float)
        num.append(p - q), o_.append(q), n_.append(p)
        cl.append((C.day if seg.startswith("fwd") else C.week)[ok])
    num, o_, n_, cl = (np.concatenate(x) for x in (num, o_, n_, cl))
    one = np.ones(len(num))
    return {"new": ratio(n_, one, cl), "old": ratio(o_, one, cl), "diff": ratio(num, one, cl)}


def history_part(C, live_cards):
    from engine15.config import voting_for
    voting = list(voting_for(GROUP))
    out = {"voting": voting, "cards": {}, "lead": {}, "up_share": {}}
    for s, _ in SEGS:                                                        # how often the market itself went up first
        up = dict((a, np.ones(C.n)) for a in ASSETS)
        out["up_share"][s] = {"both": right_rate(C, up, s), "both_96": right_rate(C, up, s, how="sign96")}
        out["up_share"][s].update(dict((a, right_rate(C, up, s, [a])) for a in ASSETS))
    full = dict((a, lead_without(C, a, None, voting)) for a in ASSETS)
    out["mix_rebuilt_max_gap_pts"] = float(max(np.nanmax(np.abs(full[a] - C.lead["asis"][a])) for a in ASSETS))
    for k in voting + [x for x in live_cards if x not in voting]:
        i = C.names.index(k)
        sig, cen, w = {}, {}, {}
        for a in ASSETS:
            z, zc = C.Z["asis"], C.Z["centred"]
            sp = C.speaks[a][:, i]
            x = (z["up_" + a][:, i].astype(float) - z["dn_" + a][:, i]) * 100.0
            xc = (zc["up_" + a][:, i].astype(float) - zc["dn_" + a][:, i]) * 100.0
            sig[a] = np.where(np.isfinite(x) & ~sp, 0.0, np.where(np.abs(x) < 1e-5, 0.0 * x, x))
            cen[a] = np.where(np.isfinite(xc) & ~sp, 0.0, xc)
            w[a] = z["w_" + a][:, i]
        loo = dict((a, lead_without(C, a, k, voting)) for a in ASSETS) if k in voting else None
        card = {"votes": k in voting, "segments": {}}
        gap, rows = -C.Z["centred"]["gap"][:, i] * 100.0, C.Z["centred"]["refit_row"] - C.lo
        for s, _ in SEGS:
            d = {}
            for mk, ms in (("both", ASSETS),) + tuple((a, [a]) for a in ASSETS):
                g = dict((a, C.seg[s] & np.isfinite(sig[a])) for a in ms)
                x, c, ww = (np.concatenate([q[a][g[a]] for a in ms]) for q in (sig, cen, w))
                sp = x != 0
                d[mk] = {"sessions": int(len(x)), "speaks_pct": float(sp.mean() * 100),
                         "lean_mean": float(x.mean()), "lean_centred_mean": float(c.mean()),
                         "standing_pts": float((x - c).mean()),
                         "up_pct_all": float((x > 0).mean() * 100), "down_pct_all": float((x < 0).mean() * 100),
                         "up_pct_speaking": float((x[sp] > 0).mean() * 100) if sp.any() else None,
                         "trust_mean": float(ww.mean()), "right": right_rate(C, sig, s, ms),
                         "right_switch_in": right_rate(C, sig, s, ms, switches="in"),
                         "right_96": right_rate(C, sig, s, ms, how="sign96")}
                if loo is not None:
                    d[mk]["without"] = paired(C, loo, C.lead["asis"], s, ms)
            sel = C.seg[s][np.minimum(rows, C.n - 1)]
            d["standing_logodds_x100"] = float(gap[sel].mean()) if sel.any() else None
            card["segments"][s] = d
        for mk in ["both"] + ASSETS:                                         # the registered reading lines
            q = [card["segments"][s][mk] for s, _ in SEGS]
            lean = None
            for side in ("up", "down"):
                if all(x[side + "_pct_all"] >= 90 for x in q):
                    lean = side
            r = [x["right"] for x in q]
            has = all(x["pct"] is not None for x in r)
            mis = has and r[0]["hi"] < 50 and r[1]["hi"] < 50 and r[2]["pct"] < 50
            only = has and r[2]["pct"] < 50 and r[0]["pct"] >= 50 and r[1]["pct"] >= 50
            card["line_" + mk] = {"standing_lean": lean, "misleads_and_stable": bool(mis), "wrong_lately_only": bool(only)}
        out["cards"][k] = card
    for v in VARIANTS:
        L = C.lead[v]
        out["lead"][v] = {}
        for s, _ in SEGS:
            x = np.concatenate([L[a][C.seg[s] & np.isfinite(L[a])] for a in ASSETS])
            out["lead"][v][s] = {
                "mean": float(x.mean()), "up_pct": float((x > 0).mean() * 100), "abs_median": float(np.median(np.abs(x))),
                "five_or_more_pct": float((np.abs(x) >= 5).mean() * 100), "right": right_rate(C, L, s),
                "right_up_calls": right_rate(C, L, s, side=1), "right_down_calls": right_rate(C, L, s, side=-1),
                "right_switch_in": right_rate(C, L, s, switches="in"), "right_96": right_rate(C, L, s, how="sign96"),
                "by_market": dict((a, right_rate(C, L, s, [a])) for a in ASSETS)}
    return out


def part2(C):
    out = {"calls": {}, "book": {}}
    for s, _ in SEGS:
        new, old = C.lead["centred"], C.lead["asis"]
        out["calls"][s] = {"both": paired(C, new, old, s), "switch_in": paired(C, new, old, s, switches="in"),
                           "sign96": paired(C, new, old, s, how="sign96")}
        out["calls"][s].update(dict((a, paired(C, new, old, s, [a])) for a in ASSETS))
    mid, fwd = (pd.Timestamp(x, tz="UTC").value // 10 ** 6 for x in (MID, FWD))
    for v in VARIANTS:
        T = []
        for a in ASSETS:
            x = pd.read_csv(os.path.join(SCRATCH, "trades_full_%s_%s.csv" % (v, a)))
            near = np.concatenate([[0], np.cumsum(near_rows(a, C.t))])
            i, j = x.i_in.values.astype(int) - C.lo, x.i_out.values.astype(int) - C.lo
            x["sw"] = (near[np.minimum(j + 1, C.n)] - near[np.maximum(i, 0)]) > 0
            T.append(x)
        T = pd.concat(T, ignore_index=True)
        out["cost_side"] = sorted(set(T.cost_side))
        sel = {"h1": T.t_in_ms < mid, "h2": (T.t_in_ms >= mid) & (T.t_in_ms < fwd), "fwd": T.t_in_ms >= fwd}
        out["book"][v] = {}
        for s, m in sel.items():
            c = lambda z: {"setups": int(len(z)), "sum_r": float(z.r_mult.sum()),                  # noqa: E731
                           "won_pct": float((z.r_mult > 0).mean() * 100) if len(z) else None,
                           "forced": int((z.why_in == "FORCED").sum())}
            out["book"][v][s] = dict({"both": c(T[m]), "switch_out": c(T[m & ~T.sw])},
                                     **dict((a, c(T[m & (T.coin == a)])) for a in ASSETS))
    p = {}
    for s in ("h1", "h2"):
        d = out["calls"][s]["both"]["diff"]
        p["1_%s" % s] = bool(d["pct"] > 0 and d["lo"] > 0)
        p["2_%s" % s] = bool(out["book"]["centred"][s]["both"]["sum_r"] >= out["book"]["asis"][s]["both"]["sum_r"])
    out["points"], out["pass"] = p, bool(all(p.values()))
    out["verdict"] = "PASS (a reason to ask the owner, not a change)" if out["pass"] else "not shown to help"
    return out


def report():
    os.makedirs(OUT, exist_ok=True)
    C = Calls()
    chk = json.load(open(os.path.join(SCRATCH, "check.json")))
    live, _pub = live_part(C)
    say("live part done")
    hist = history_part(C, list(live["cards"]))
    say("history part done")
    p2 = part2(C)
    say("part 2: %s %s" % (p2["verdict"], p2["points"]))
    res = {"registered": "H173, commit d30e4f6", "rebuild_check": chk, "live": live, "history": hist, "part2": p2,
           "span": [str(C.t[0]), str(C.t[-1])],
           "first_call": str(C.t[int(np.argmax(np.isfinite(C.lead["asis"]["WTI"])))]), "draws": DRAWS, "seed": SEED}
    rnd = lambda x: (round(x, 3) if isinstance(x, float) else dict((k, rnd(v)) for k, v in x.items())      # noqa: E731
                     if isinstance(x, dict) else [rnd(v) for v in x] if isinstance(x, list) else x)
    json.dump(rnd(res), open(os.path.join(OUT, "results.json"), "w"), indent=1)
    tables(res)


def tables(res):
    """results.json as plain tables (tables.md, folded into report.md)."""
    L, H, P = res["live"], res["history"], res["part2"]
    r = lambda d: "n/a" if d["pct"] is None else "%.1f (%.1f-%.1f)" % (d["pct"], d["lo"], d["hi"])        # noqa: E731
    p1 = lambda d: "n/a" if d["pct"] is None else "%.1f" % d["pct"]                                       # noqa: E731
    df = lambda d: "n/a" if d["pct"] is None else "%+.2f (%+.2f to %+.2f)" % (d["pct"], d["lo"], d["hi"])  # noqa: E731
    o = []
    cards = sorted(H["cards"], key=lambda k: (not H["cards"][k]["votes"],
                                              H["cards"][k]["segments"]["h1"]["both"]["right"]["pct"] or 99))
    o += ["## Rebuild check against H133 (to 30 Nov 2026, switches left in)", "",
          "| Lead, half | right rate, here / H133 | calls | setups | summed R | within limits |", "|---|---|---|---|---|---|"]
    for k, c in res["rebuild_check"].items():
        if k != "passes":
            o.append("| %s | %.2f / %.2f | %d / %d | %d / %d | %+.1f / %+.1f | %s |" % (
                k, c["rate"], c["rate_h133"], c["calls"], c["calls_h133"], c["setups"], c["setups_h133"], c["sum_r"],
                c["sum_r_h133"], "yes" if c["ok"] else "NO"))
    o += ["", "## How often oil itself went up first (decided calls, switch calls out)", "", "| | both | WTI | Brent |",
          "|---|---|---|---|"]
    for s, nm in SEGS:
        u = H["up_share"][s]
        o.append("| %s | %s | %s | %s |" % (nm, r(u["both"]), p1(u["WTI"]), p1(u["BRENT"])))
    o += ["", "## History: each card's own sign, WTI and Brent together", "",
          "| card | votes | right %, first half | right %, second half | right %, forward | 96 bars later: first / second / fwd "
          "| switch calls left in: first / second / fwd |", "|---|---|---|---|---|---|---|"]
    for k in cards:
        g = [H["cards"][k]["segments"][s]["both"] for s, _ in SEGS]
        o.append("| %s | %s | %s | %s |" % (k, "yes" if H["cards"][k]["votes"] else "no", " | ".join(r(x["right"]) for x in g),
                                           " | ".join(" / ".join(p1(x[q]) for x in g) for q in ("right_96", "right_switch_in"))))
    o += ["", "## History: each card by market, right % (first / second / forward)", "", "| card | WTI | Brent |", "|---|---|---|"]
    for k in cards:
        o.append("| %s | %s |" % (k, " | ".join(" / ".join(r(H["cards"][k]["segments"][s][a]["right"]) for s, _ in SEGS)
                                               for a in ASSETS)))
    o += ["", "## History: the cards' lean (points = up odds minus down odds x 100; first / second / forward)", "",
          "| card | mean lean | standing part (centring removes) | standing part, log-odds x100 | sessions leaning up % "
          "| leaning down % | speaks % | mean trust % | standing lean by the line |", "|---|---|---|---|---|---|---|---|---|"]
    for k in cards:
        c = H["cards"][k]
        g = [c["segments"][s]["both"] for s, _ in SEGS]
        tri = lambda q, f="%.1f": " / ".join(f % x[q] for x in g)                                          # noqa: E731
        o.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            k, tri("lean_mean", "%+.2f"), tri("standing_pts", "%+.2f"),
            " / ".join("%+.1f" % c["segments"][s]["standing_logodds_x100"] for s, _ in SEGS), tri("up_pct_all"),
            tri("down_pct_all"), tri("speaks_pct", "%.0f"), " / ".join("%.1f" % (100 * x["trust_mean"]) for x in g),
            "; ".join("%s %s" % (m, c["line_" + m]["standing_lean"]) for m in ["both"] + ASSETS
                      if c["line_" + m]["standing_lean"]) or "no"))
    o += ["", "## History: the Lead with one card left out, minus the Lead as it is (right rate, points, same calls)", "",
          "| card left out | first half | second half | forward |", "|---|---|---|---|"]
    for k in cards:
        if H["cards"][k]["votes"]:
            o.append("| %s | %s |" % (k, " | ".join(df(H["cards"][k]["segments"][s]["both"]["without"]["diff"]) for s, _ in SEGS)))
    o += ["", "## The registered reading lines", "", "| card | misleads oil, and stable | wrong lately, not stable |", "|---|---|---|"]
    for k in cards:
        c = H["cards"][k]
        w = lambda q: ", ".join(m for m in ["both"] + ASSETS if c["line_" + m][q]) or "no"                 # noqa: E731
        o.append("| %s | %s | %s |" % (k, w("misleads_and_stable"), w("wrong_lately_only")))
    o += ["", "## The Lead in history", "", "| Lead | segment | mean | up % | median size | 5 points or more % | right % "
          "| up calls | down calls | WTI | Brent | 96 bars later | switches in |", "|" + "---|" * 13]
    for v in VARIANTS:
        for s, nm in SEGS:
            x = H["lead"][v][s]
            o.append("| %s | %s | %+.2f | %.0f | %.2f | %.1f | %s | %s (%d) | %s (%d) | %s | %s | %s | %s |" % (
                v, nm, x["mean"], x["up_pct"], x["abs_median"], x["five_or_more_pct"], r(x["right"]), p1(x["right_up_calls"]),
                x["right_up_calls"]["n"], p1(x["right_down_calls"]), x["right_down_calls"]["n"], p1(x["by_market"]["WTI"]),
                p1(x["by_market"]["BRENT"]), p1(x["right_96"]), p1(x["right_switch_in"])))
    o += ["", "## Live, as published (11 Nov to 11 Dec 2026), WTI and Brent together", "",
          "Journal rows %s; matched to stored bars by price %s %%." % (
              L["rows"], dict((a, round(x, 1)) for a, x in L["price_match_pct"].items())), "",
          "| card | mean pull | pulled up % | pulled down % | own lean, mean | own lean up % | down % | mean trust % | right % "
          "| to 25 Nov | from 26 Nov | WTI | Brent | 96 bars later |", "|" + "---|" * 14]
    lc = sorted(L["cards"], key=lambda k: -L["cards"][k]["both"]["trust_mean"] * L["cards"][k]["both"]["steps"])
    for k in lc:
        b = L["cards"][k]
        x = b["both"]
        o.append("| %s | %+.2f | %.0f | %.0f | %+.2f | %.0f | %.0f | %.1f | %s | %s | %s | %s | %s | %s |" % (
            k, x["pull_mean"], x["pull_up_pct"], x["pull_down_pct"], x["lean_mean"], x["up_pct"], x["down_pct"],
            100 * x["trust_mean"], r(x["right"]["fwd"]), p1(x["right"]["fwd_a"]), p1(x["right"]["fwd_b"]),
            p1(b["WTI"]["right"]["fwd"]), p1(b["BRENT"]["right"]["fwd"]), p1(x["right_96"])))
    x = L["lead"]["both"]
    o.append("| **the Lead** | | | | %+.2f | %.0f | %.0f | | %s | %s | %s | %s | %s | %s |" % (
        x["lean_mean"], x["up_pct"], x["down_pct"], r(x["right"]["fwd"]), p1(x["right"]["fwd_a"]), p1(x["right"]["fwd_b"]),
        p1(L["lead"]["WTI"]["right"]["fwd"]), p1(L["lead"]["BRENT"]["right"]["fwd"]), p1(x["right_96"])))
    wk = list(L["weeks"])
    o += ["", "Right % by week (Monday's date), own sign, decided calls, switch calls out:", "",
          "| card | %s |" % " | ".join(L["weeks"][w] for w in wk), "|---|" + "---|" * len(wk)]
    for k in lc:
        o.append("| %s | %s |" % (k, " | ".join(p1(L["cards"][k]["both"]["right"][w]) for w in wk)))
    o.append("| **the Lead** | %s |" % " | ".join(p1(x["right"][w]) for w in wk))
    o.append("| calls | %s |" % " | ".join(str(x["right"][w]["n"]) for w in wk))
    o += ["", "Published Lead, up calls %s of %d, down calls %s of %d. Published against replayed: %s." % (
        r(L["lead"]["up_calls"]["fwd"]), L["lead"]["up_calls"]["fwd"]["n"], r(L["lead"]["down_calls"]["fwd"]),
        L["lead"]["down_calls"]["fwd"]["n"], json.dumps(dict((k, round(v, 2)) for k, v in L["published_vs_replay"].items()))),
        "", "| the page's own sum (switches in) | recomputed here | as published |", "|---|---|---|"]
    for q in ("last_30_days", "last_7_days"):
        o.append("| %s | %s of %d | %s of %d |" % (q.replace("_", " "), r(L[q]["replay"]), L[q]["replay"]["n"],
                                                 r(L[q]["published"]), L[q]["published"]["n"]))
    q = L["page_window"]
    o += ["", "The page's \"30 days\" is 2,880 stored sessions: for oil it starts %s. Calls before the first published oil "
          "call: %s of %d; since it: %s of %d (recomputed, switches in)." % (
              q["starts"][:16], r(q["before_the_first_oil_call"]), q["before_the_first_oil_call"]["n"],
              r(q["since_the_first_oil_call"]), q["since_the_first_oil_call"]["n"])]
    o += ["", "## Part 2: the centred Lead against the Lead as it is (same calls)", "",
          "| segment | calls | as it is | centred | difference (90% range) | WTI | Brent | 96 bars later | switches in |",
          "|" + "---|" * 9]
    for s, nm in SEGS:
        c = P["calls"][s]
        o.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            nm, c["both"]["diff"]["n"], p1(c["both"]["old"]), p1(c["both"]["new"]), df(c["both"]["diff"]), df(c["WTI"]["diff"]),
            df(c["BRENT"]["diff"]), df(c["sign96"]["diff"]), df(c["switch_in"]["diff"])))
    o += ["", "| trail Setups book, summed R (setups) | as it is | centred | WTI | Brent | without setups that meet a switch |",
          "|---|---|---|---|---|---|"]
    b = lambda q: " / ".join("%+.1f" % P["book"][v][s][q]["sum_r"] for v in VARIANTS)                     # noqa: E731
    for s, nm in SEGS:
        o.append("| %s | %+.1f (%d) | %+.1f (%d) | %s | %s | %s |" % (
            nm, P["book"]["asis"][s]["both"]["sum_r"], P["book"]["asis"][s]["both"]["setups"],
            P["book"]["centred"][s]["both"]["sum_r"], P["book"]["centred"][s]["both"]["setups"], b("WTI"), b("BRENT"),
            b("switch_out")))
    o += ["", "Setups opened by the forced rule (the Lead under its 5-point bar), as it is / centred: %s." % "; ".join(
        "%s %d of %d / %d of %d" % ((nm,) + tuple(P["book"][v][s]["both"][q] for v in VARIANTS for q in ("forced", "setups")))
        for s, nm in SEGS)]
    o += ["", "Points: %s. Verdict: **%s**." % (json.dumps(P["points"]), P["verdict"])]
    open(os.path.join(OUT, "tables.md"), "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")


if __name__ == "__main__":
    {"build": build, "fits": fits, "books": books, "check": check, "report": report}[sys.argv[1]]()
