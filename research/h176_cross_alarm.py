# -*- coding: utf-8 -*-
"""H176: the cross-market rally alarm. When H171's no-hindsight 24-hour alarm rings on one market, the shorts open on the
other seven Setups books are halved. Registered in research/HYPOTHESES.md (H176) before this file. History only, research
only: it changes no engine file and no config, and it never writes outside H176_WORK and H176_OUT.

It runs on the server (research/h176_box.sh), one group at a time, and reads the live bars and the reading cache READ ONLY:
    python -X utf8 research/h176_cross_alarm.py prep GROUP     # crypto metals fx index energy: the odds and the Setups books
    python -X utf8 research/h176_cross_alarm.py run            # the check, the rule, the draws, the variants, the report

H171_DATA   the data folder (bars, evcache); on the box /data/mind15/data      H176_WORK   private, small (under 400 MB)
H176_OUT    report.md and results.json
"""
import json
import os
import pickle
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research"))

OUT = os.environ.get("H176_OUT", os.path.join(ROOT, "research", "out", "h176_cross_alarm"))
WORK = os.environ.get("H176_WORK", os.path.join(OUT, "cache"))
os.environ["H171_WORK"] = WORK                                   # h171's readers look here

import h171_rally_drill as h171  # noqa: E402  (the replay, the alarm, the grid: one code path with H171)
from engine15 import data, evcache, evidence, exits, labels, leanprep, model, shadows  # noqa: E402
from engine15.config import CFG, voting_for  # noqa: E402

MARKETS, DAY, BAR, SHORT, say = h171.MARKETS, h171.DAY, h171.BAR, h171.SHORT, h171.say
TWIN = {"BTCUSDT": "ETHUSDT", "ETHUSDT": "BTCUSDT", "XAUUSD": "XAGUSD", "XAGUSD": "XAUUSD", "WTI": "BRENT", "BRENT": "WTI"}


def ms(s):
    return int(pd.Timestamp(s, tz="UTC").value // 10 ** 6)


T0, MID, T1 = ms("2020-02-05"), ms("2023-06-26"), ms("2026-11-09")
WEEK0 = ms("2020-02-03")                                         # a Monday
DRAWS, SEED = 5000, 176


# ------------------------------------------------------------------ the odds and the books (H171's, from the reading cache)
EV_COLS = ("atr1h", "shock", "tide", "htf_bias", "release_soon", "atr15", "sw_lo_15m", "sw_hi_15m") + tuple(shadows.TARGET_COLS)


LIVE_ONLY = ("kr_ret_15m", "kr_up_15m", "kr_ret_1h", "kr_up_1h", "ob_imb_05", "ob_imb_2", "ob_wall", "oi_chg_1h", "oi_chg_24h", "news_score", "news_heat")


def without_live(X):
    """The feature matrix with the live-only readings empty (0.0, "no read"), as H171 ran: the live cache holds them."""
    return evcache.FeatureRows([None if f in LIVE_ONLY else s for f, s in zip(evidence.FEATURES, X._src)], X._lo, X._n)


def h171_results():
    return json.load(open(os.path.join(ROOT, "research", "out", "h171_rally_drill", "results.json"), encoding="utf-8"))


def odds_of(X, ready, y, res, cfg, birth_idx, floor_idx, n, fits_dir):
    """leanprep.prepare_live's own second half (refits, trust, votes, cap, mix), one voice's columns at a time so that the
    whole feature matrix is never in memory. tests/test_h176.py holds it to backtest.prepare's odds."""
    probs, models, rep = leanprep.walk_forward_cached(X, ready, y, cfg, birth_idx, min(floor_idx, birth_idx), n, fits_dir)
    lo = birth_idx
    trust = leanprep.trust_tail(probs, y, res, cfg, lo, n)
    if cfg.get("voting"):
        trust = trust * np.array([1.0 if v in cfg["voting"] else 0.0 for v in model.VOICE_NAMES])
        trust = trust / trust.sum(axis=1, keepdims=True)
    trust = model.cap_shares(trust, cfg.get("trust_cap"))
    odds = {}
    for a in X:
        speaks = np.zeros((n - lo, len(model.VOICE_NAMES)), bool)
        for vi, v in enumerate(model.VOICE_NAMES):
            if model._COLS[v] and (not cfg.get("voting") or v in cfg["voting"]):   # a card without a vote has no share anyway
                for s in range(lo, n, 30000):
                    z = min(s + 30000, n)
                    speaks[s - lo:z - lo, vi] = np.abs(np.asarray(X[a][s:z][:, model._COLS[v]])).sum(axis=1) > 0
        w = trust * speaks
        tot = w.sum(axis=1, keepdims=True)
        w = model.cap_shares(np.where(tot > 0, w / np.where(tot > 0, tot, 1.0), trust), cfg.get("trust_cap"))
        odds[a] = np.full((n, 3), np.nan)
        odds[a][lo:] = model.mix(probs[a].arr, w)
    return odds, rep


def load_group(group, end):
    """The group's readings, grades and bars up to `end`, from the live engine's reading cache, opened read only."""
    assets = h171.GROUPS[group]
    cfg = dict(CFG, assets=tuple(assets), voting=voting_for(group), centred_prior=leanprep.centred_for(CFG, group))
    if group in CFG.get("group_horizon", {}):
        cfg["horizon"] = CFG["group_horizon"][group]
    ev, X, ready, px, tms = {}, {}, {}, {}, None
    for a in assets:
        st = evcache.AssetStore(os.path.join(evcache.CACHE_DIR, group, a))
        if not st.load():
            sys.exit("no reading cache for %s/%s: nothing is built here, stop" % (group, a))
        t = st.times_ms()
        if tms is None:
            tms = t
        k = min(len(t), len(tms))
        if not np.array_equal(t[:k], tms[:k]):
            sys.exit("the reading caches of %s disagree on their rows" % group)
        tms = tms[:k]
        n = int(np.searchsorted(tms, end, side="right"))
        fr = st.frame(pd.RangeIndex(st.meta["n"]))
        ev[a] = pd.DataFrame(dict((c, fr[c].values[:n].copy()) for c in EV_COLS if c in fr.columns))
        del fr
        if list(st.meta["features"]) != list(evidence.FEATURES):
            sys.exit("the reading cache of %s/%s has other features than this code" % (group, a))
        X[a], ready[a] = without_live(st.X()[:n]), st.ready()[:n]
    tms = tms[:n]
    times = pd.DatetimeIndex(pd.to_datetime(tms, unit="ms", utc=True))
    y, res = {}, {}
    for a in assets:
        ev[a].index = times
        b = data.load(a).reindex(times)
        if b["close"].isna().any():
            sys.exit("%s: %d cached rows without a bar" % (a, int(b["close"].isna().sum())))
        px[a] = dict((k, b[k].values.astype(float)) for k in ("open", "high", "low", "close"))
        y[a], res[a] = labels.triple_barrier(px[a]["open"], px[a]["high"], px[a]["low"], (cfg["barrier_atr"] * ev[a]["atr1h"]).values, cfg["horizon"])
    return cfg, assets, times, tms, ev, X, ready, px, y, res


def cmd_prep(group):
    os.makedirs(WORK, exist_ok=True)
    t0 = time.time()
    end = int(pd.Timestamp(h171_results()["groups"][group]["last"]).value // 10 ** 6)          # H171's last shared bar
    cfg, assets, times, tms, ev, X, ready, px, y, res = load_group(group, end)
    n = len(tms)
    lo = int(times.searchsorted(pd.Timestamp(cfg["birth"], tz="UTC")))
    floor = int(times.searchsorted(pd.Timestamp(cfg.get("train_floor", cfg["birth"]), tz="UTC")))
    say("%s: %d rows read from the cache (%.0f s)" % (group, n, time.time() - t0))
    odds, rep = odds_of(X, ready, y, res, cfg, lo, floor, n, os.path.join(WORK, "fits_" + group))
    say("%s: odds done, %s (%.0f s)" % (group, rep, time.time() - t0))
    prep = {"cfg": cfg, "assets": assets, "times": times, "ev": ev, "px": px, "odds": odds}
    meta = {"markets": {}}
    for a in assets:
        name = h171.book_name("setups", a)
        spec = shadows.CHALLENGERS[name]
        aux = shadows.aux_from_ev(ev[a], px[a])
        b = shadows.run_challenger(name, prep, a, lo, n, aux=aux)
        p = h171.h166.period(b, times, lo, n, lo)
        acfg = shadows.asset_cfg(a, dict(cfg, **spec["cfg"]))
        meta["markets"][a] = {"first_idx": int(np.argmax(np.isfinite(odds[a][:, 0]))), "lo": lo, "books": {"setups": {
            "book": name, "rule": spec["rule"], "settings": dict((k, acfg.get(k)) for k in ("cost_side", "leverage_cap", "fill_delay_bars", "early_fill")),
            "gain_pct": p["gain_pct"], "worst_fall_pct": p["worst_fall_pct"], "trades": p["trades"], "open_at_end": b["state"]}}}
        np.savez_compressed(os.path.join(WORK, "book_%s.npz" % a), tms=tms, close=px[a]["close"], eq_setups=b["equity"],
                            lead=odds[a][:, labels.UP] - odds[a][:, labels.DOWN])
        b["trades"].to_csv(os.path.join(WORK, "trades_setups_%s.csv" % a), index=False)
        with open(os.path.join(WORK, "inputs_%s.pkl" % a), "wb") as fh:
            pickle.dump({"inp": shadows.book_inputs(prep, a), "cfg": acfg, "rule": spec["rule"], "lo": lo, "hi": n, "times_ms": tms,
                         "aux": {"atr15": aux["atr15"], "sw_lo": aux["sw_lo"], "sw_hi": aux["sw_hi"], "targets": aux["targets"]}}, fh, 4)
        say("%s (%s): gain %.2f%%, worst fall %.2f%%, %d trades" % (a, name, p["gain_pct"], p["worst_fall_pct"], p["trades"]))
    with open(os.path.join(WORK, "meta_%s.json" % group), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, default=str)
    say("done", group)


# ------------------------------------------------------------------ one book: its shorts, and what halving one does
class Book:
    def __init__(self, m, grid):
        self.m, self.D = m, h171.load_market(m, WORK)
        with open(os.path.join(WORK, "inputs_%s.pkl" % m), "rb") as fh:
            self.I = pickle.load(fh)
        B = h171.load_book(self.D, "setups")
        self.tms, self.eq, self.c, self.o = self.D["tms"], B["eq"], self.D["c"], self.I["inp"]["px"]["open"].astype(float)
        self.lo, self.n = self.D["lo"], len(self.tms)
        self.fee, self.delay = float(self.I["cfg"]["cost_side"]), int(self.I["cfg"].get("fill_delay_bars", 0) or 0)
        early = bool(self.I["rule"].get("early")) and self.I["cfg"].get("early_fill") is True
        low = self.I["inp"]["px"]["low"].astype(float)
        rows = [(int(r.i_in), int(r.i_out), r.p_in, r.qty, r.target_1, r.why_in, r.why_out, r.equity) for r in B["tr"].itertuples() if r.side < 0]
        st = self.D["meta"]["books"]["setups"]["open_at_end"]
        if st["pos"] == -1:
            rows.append((int(st["i_in"]), self.n, st["entry"], st["qty0"], st["t1"] if st["t1"] is not None else np.nan, st["why_in"], "OPEN", np.nan))
        self.tid, self.act = np.full(self.n, -1), np.full(self.n, -1)
        self.tr = []
        for k, (i0, i1, p, q, t1, wi, wo, after) in enumerate(rows):
            hit = np.flatnonzero(low[i0:min(i1 + 1, self.n)] <= t1) if t1 == t1 else []
            self.tr.append({"i0": i0, "i1": i1, "p": p, "q": q, "t1": i0 + int(hit[0]) if len(hit) else self.n + 9, "F": after, "why": wo})
            a = i0 - 1 if early and wi in ("ENTER", "FORCED") else i0
            i = np.arange(a, min(i1, self.n - 1 - self.delay))
            j = i + 1 + self.delay
            good = (j < i1) | ((j == i1) & (not wo.endswith("FLIP")))   # gone by then, or flipped at that very open: left alone
            good &= self.tms[j] < T1
            self.tid[a:min(i1, self.n)] = k
            self.act[i[good]] = j[good]
        self.close_ms = self.tms + BAR
        self.gi = np.searchsorted(grid, self.tms)
        e = self.eq
        self.step = np.zeros(self.n)
        self.step[self.lo + 1:] = e[self.lo + 1:] / e[self.lo:-1] - 1.0
        self.step[self.lo] = e[self.lo] / 10000.0 - 1.0
        k = np.flatnonzero(self.act >= 0)                         # the closes a random halving may use
        self.el, self.el_week = k, (self.close_ms[k] - 1 - WEEK0) // (7 * DAY)

    def at(self, t):
        """The last bar closed by time t."""
        return int(np.searchsorted(self.close_ms, t, side="right")) - 1

    def halved(self, k, j):
        """Trade k halved at the open of bar j. -> (first bar, the new step returns to its end, factor after it, % effect)."""
        t, eq = self.tr[k], self.eq
        q = t["q"] * (1.0 - exits.PART) if t["t1"] < j else t["q"]
        P = self.o[j]
        Mp = eq[j - 1] - q * (P - self.c[j - 1])
        cost = self.fee * (q / 2.0) * (t["p"] + P)
        e = min(t["i1"], self.n)
        path = Mp + 0.5 * (eq[j:e] - Mp) - cost
        if t["i1"] < self.n:
            f = (Mp + 0.5 * (t["F"] - Mp) - cost) / t["F"]
            path = np.append(path, eq[e] * f)
        else:
            f = 1.0
        end = int(np.searchsorted(self.tms, T1)) - 1               # a trade still open at the end of the window is read there
        if t["i1"] <= end:
            eff = (f - 1.0) * t["F"] / Mp * 100
        else:
            eff = (path[end - j] - eq[end]) / Mp * 100
        new = path / np.concatenate([[eq[j - 1]], path[:-1]]) - 1.0
        return j, new, f, eff


def equity_after(B, acts):
    """The whole equity curve with these halvings [(k, j)], by the fast arithmetic (for the check against the engine)."""
    s = B.step.copy()
    for k, j in acts:
        a, new, _, _ = B.halved(k, j)
        s[a:a + len(new)] = new
    out = np.full(B.n, np.nan)
    out[B.lo:] = 10000.0 * np.cumprod(1.0 + s[B.lo:])
    return out


def engine_run(B, events, mode):
    """The engine's own book, stopped at each event and resumed from its state. events: halve -> bars j whose open takes
    half off; close -> bars i at whose close an exit at the next open (the engine's own pending order) is laid in."""
    I, inp = B.I, B.I["inp"]
    tgt = I["aux"]["targets"]
    eq, st, at, done = np.full(B.n, np.nan), None, B.lo, []

    def go(a, z, state):
        r = shadows.run(inp["px"], inp["odds"], inp["shock"], inp["tide"], inp["unit"], I["cfg"], a, z, state=state, bias=inp["bias"], guard=inp["guard"],
                        rule=I["rule"], aux=I["aux"], times_ms=I["times_ms"], row_of=lambda k: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float))
        eq[a:z] = r["equity"][a:z]
        return r["state"]
    for x in events:
        z = x if mode == "halve" else x + 1
        if z > at:
            st, at = go(at, z, st), z
        if st["pos"] != -1:
            assert mode == "close"
            continue
        if mode == "close":
            if st["pending"] is None:
                st["pending"] = ["XALARM", 0, "x_alarm"] + ([B.delay] if B.delay else [])
                done.append(x)
            continue
        h, P = st["qty"] / 2.0, float(B.o[x])
        gross, fees = -h * (P - st["entry"]), B.fee * h * (st["entry"] + P)
        p = st["part"] or {"pnl": 0.0, "fees": 0.0, "qpx": 0.0, "q": 0.0, "tags": []}
        st["part"] = {"pnl": p["pnl"] + gross - fees, "fees": p["fees"] + fees, "qpx": p["qpx"] + h * P, "q": p["q"] + h, "tags": p["tags"] + ["XHALF"]}
        st["eq"], st["fees"], st["qty"] = st["eq"] + gross - fees, st["fees"] + fees, st["qty"] - h
        done.append(x)
    go(at, I["hi"], st)
    return eq, done


# ------------------------------------------------------------------ the group
class Group:
    def __init__(self, Bs, grid):
        self.Bs, self.grid = Bs, grid
        self.base = np.zeros(len(grid))
        for B in Bs.values():
            self.base[B.gi] += B.step / len(Bs)
        self.cut = [int(np.searchsorted(grid, t)) for t in (T0, MID, T1)]

    def steps(self, acts):
        s, N = self.base.copy(), len(self.Bs)
        for m, k, j in acts:
            B = self.Bs[m]
            a, new, _, _ = B.halved(k, j)
            z = a + len(new)
            s[B.gi[a:z]] += (new - B.step[a:z]) / N
        return s

    def read(self, s):
        """-> [(change %, largest fall %) of the first half, the second half, the whole verdict window]."""
        out, (a, b, z) = [], self.cut
        for x, y in ((a, b), (b, z), (a, z)):
            v = np.cumprod(1.0 + s[x:y])
            out += [(v[-1] - 1) * 100, float((v / np.maximum(np.maximum.accumulate(v), 1.0)).min() - 1) * 100]
        return np.array(out)


def alarms(Bs):
    """H171's sudden no-hindsight rally alarms: [(time the bar closed, market)], sorted."""
    q, out, n = h171.SPEEDS["sudden"], [], {}
    for m, B in Bs.items():
        mv = h171.plain_move(B.tms, B.c, q["win"] * DAY, 1)
        P = h171.prior_pct(mv, B.tms, q["pct"], h171.MIN_PRIOR)
        e = h171.episodes(B.tms, B.c, B.D["first"], q["win"] * DAY, q["cap"] * DAY, mv, P, 1)
        n[m] = len(e)
        out += [(int(B.tms[x["T"]]) + BAR, m) for x in e]
    return sorted(out), n


def rule_acts(Bs, al, twins=True):
    used, acts = set(), []
    for t, src in al:
        if not T0 <= t < T1:
            continue
        for m, B in Bs.items():
            if m == src or (not twins and TWIN.get(m) == src):
                continue
            i = B.at(t)
            if i < B.lo or B.act[i] < 0 or (m, B.tid[i]) in used:
                continue
            used.add((m, B.tid[i]))
            acts.append({"m": m, "k": int(B.tid[i]), "j": int(B.act[i]), "t": t, "src": src, "week": int((t - 1 - WEEK0) // (7 * DAY))})
    return acts


def cell_of(w):
    d = pd.Timestamp(WEEK0 + int(w) * 7 * DAY, unit="ms")
    return "%d" % d.year + (("a" if WEEK0 + int(w) * 7 * DAY < MID else "b") if d.year == 2023 else "")


def draw(Bs, acts, cells, rng):
    """One random copy: each acted week moved whole to another week of its cell; same book, same count, see the rule text."""
    out, used, lost = [], set(), 0
    by = {}
    for a in acts:
        by.setdefault(cell_of(a["week"]), {}).setdefault(a["week"], []).append(a)
    for c, ws in by.items():
        pool = cells[c]
        for w, new in zip(sorted(ws), rng.choice(pool, size=len(ws), replace=False)):
            for a in ws[w]:
                B, m = Bs[a["m"]], a["m"]
                i = B.at(a["t"] + (int(new) - w) * 7 * DAY)
                if i >= B.lo and B.act[i] >= 0 and (m, B.tid[i]) not in used:
                    pass
                else:
                    i = -1
                    x, y = np.searchsorted(B.el_week, pool[0]), np.searchsorted(B.el_week, pool[-1], side="right")
                    wk = np.unique(B.el_week[x:y])
                    for v in wk[np.argsort(np.abs(wk - new), kind="stable")]:
                        p, q = np.searchsorted(B.el_week, v), np.searchsorted(B.el_week, v, side="right")
                        cand = B.el[p:q]
                        free = np.array([(m, t) not in used for t in B.tid[cand]])
                        if free.any():
                            i = int(rng.choice(cand[free]))
                            break
                    if i < 0:
                        lost += 1
                        continue
                used.add((m, B.tid[i]))
                out.append((m, int(B.tid[i]), int(B.act[i])))
    return out, lost


KEYS = ("h1_chg", "h1_fall", "h2_chg", "h2_fall", "all_chg", "all_fall")


def against_draws(G, Bs, acts, cells, say_as):
    rng, R, lost, t0 = np.random.RandomState(SEED), np.empty((DRAWS, 6)), 0, time.time()
    for d in range(DRAWS):
        x, q = draw(Bs, acts, cells, rng)
        lost += q
        R[d] = G.read(G.steps(x))
        if d in (49, 999):
            say("%s: %d draws in %.0f s" % (say_as, d + 1, time.time() - t0))
    return R, lost


def cmd_run():
    os.makedirs(OUT, exist_ok=True)
    old = h171_results()
    Ds = dict((m, h171.load_market(m, WORK)) for m in MARKETS)
    t0, t1 = min(D["tms"][D["first"]] for D in Ds.values()), max(D["tms"][-1] for D in Ds.values())
    grid = np.arange(t0, t1 + 1, BAR, dtype=np.int64)               # H171's own grid
    early = np.arange(min(D["tms"][D["lo"]] for D in Ds.values()), t0, BAR, dtype=np.int64)
    full = np.concatenate([early, grid])                            # the books start a few weeks before the first odds (flat)
    Bs = dict((m, Book(m, full)) for m in MARKETS)
    G = Group(Bs, full)
    # ---- the check, first
    mk = dict((m, g["markets"][m]["books"]["setups"]) for g in old["groups"].values() for m in g["markets"])
    chk = {"books": {}}
    for m, B in Bs.items():
        a = B.D["meta"]["books"]["setups"]
        same = all(a[k] == mk[m][k] for k in ("gain_pct", "worst_fall_pct", "trades"))
        chk["books"][m] = {"here": [a["gain_pct"], a["worst_fall_pct"], a["trades"]], "h171": [mk[m][k] for k in ("gain_pct", "worst_fall_pct", "trades")],
                           "last_bar": [h171.jd(B.tms[-1]), old["window"][m][1]], "same_as_h171": bool(same)}
    v = np.cumprod(1 + G.base)
    chk["group"] = {"change_pct": round((v[-1] - 1) * 100, 2), "worst_fall_pct": round(float((v / np.maximum.accumulate(v)).min() - 1) * 100, 2)}
    gi = old["joint"]["setups"]["index"]
    chk["group_h171"] = {"change_pct": gi["change_pct"], "worst_fall_pct": gi["worst_fall_pct"]}
    al, n_al = alarms(Bs)
    chk["alarms"], chk["alarms_h171"] = n_al, dict((m, old["counts"]["%s sudden_alarm rally" % m]) for m in MARKETS)
    chk["same"] = bool(all(b["same_as_h171"] for b in chk["books"].values()) and chk["group"] == chk["group_h171"] and chk["alarms"] == chk["alarms_h171"])
    say("the check against H171:", json.dumps(chk))
    with open(os.path.join(WORK, "check.json"), "w", encoding="utf-8") as fh:
        json.dump(chk, fh, indent=1)
    if not chk["same"] and "--go-on" not in sys.argv:               # the server's later files may differ: a person looks first
        sys.exit("the books without the rule are not H171's (check.json): stopped before any H176 number; --go-on to go on and say so")
    res = {"registered": "H176, research/HYPOTHESES.md", "version": h171.CFG["version"], "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "window": [h171.jd(T0), h171.jd(MID), h171.jd(T1)], "draws": DRAWS, "seed": SEED, "check": chk}
    weeks = np.arange(0, (T1 - 1 - WEEK0) // (7 * DAY) + 1)
    cells = {}
    for w in weeks:
        cells.setdefault(cell_of(w), []).append(int(w))
    cells = dict((c, np.array(x)) for c, x in cells.items())
    base = G.read(G.base)
    res["base"] = dict(zip(KEYS, np.round(base, 3).tolist()))
    res["alarms_in_window"] = int(sum(T0 <= t < T1 for t, _ in al))
    for name, twins in (("primary", True), ("A_twins_left_out", False)):
        acts = rule_acts(Bs, al, twins)
        mine = [(a["m"], a["k"], a["j"]) for a in acts]
        val = G.read(G.steps(mine))
        worst = {}
        for m, B in Bs.items():                                     # the fast arithmetic against the engine itself
            ev = [(k, j) for x, k, j in mine if x == m]
            e, done = engine_run(B, sorted(j for _, j in ev), "halve")
            f = equity_after(B, ev)
            worst[m] = float(np.nanmax(np.abs(e[B.lo:] / f[B.lo:] - 1)))
            assert len(done) == len(ev)
        say(name, "engine against arithmetic, largest relative gap", max(worst.values()))
        assert max(worst.values()) < 1e-6
        R, lost = against_draws(G, Bs, acts, cells, name)
        beat = (val[None, :] > R).mean(axis=0) * 100
        r = {"halvings": len(acts), "value": dict(zip(KEYS, np.round(val, 3).tolist())), "beats_draws_pct": dict(zip(KEYS, np.round(beat, 2).tolist())),
             "draws": dict((k, {"p5": round(float(np.percentile(R[:, i], 5)), 3), "median": round(float(np.median(R[:, i])), 3), "p95": round(float(np.percentile(R[:, i], 95)), 3)}) for i, k in enumerate(KEYS)),
             "draws_better_than_base_pct": dict(zip(KEYS, np.round((R > base[None, :]).mean(axis=0) * 100, 1).tolist())),
             "halvings_dropped_in_all_draws": int(lost), "engine_check_max_gap": max(worst.values()),
             "pass": {}}
        for h in ("h1", "h2"):
            i = KEYS.index(h + "_chg")
            r["pass"][h] = {"1_not_worse": bool(val[i] >= base[i]), "2_fall_shallower": bool(val[i + 1] > base[i + 1]), "3_beats_95pct_of_draws": bool(beat[i] >= 95.0)}
        r["all_pass"] = bool(all(x for h in r["pass"].values() for x in h.values()))
        A = pd.DataFrame(acts)
        A["eff"] = [Bs[m].halved(k, j)[3] for m, k, j in mine]
        A["twin"] = [TWIN.get(a) == b for a, b in zip(A.m, A.src)]
        A["half"], A["cell"] = np.where(A.t < MID, 1, 2), [cell_of(w) for w in A.week]
        r["acted"] = {"by_book": dict((m, int((A.m == m).sum())) for m in MARKETS), "by_alarm_market": dict((m, int((A.src == m).sum())) for m in MARKETS),
                      "by_cell": dict((c, int((A.cell == c).sum())) for c in cells), "twin": int(A.twin.sum()), "weeks": int(A.week.nunique()),
                      "alarms_that_acted": int(A.groupby(["t", "src"]).ngroups), "short_trades": dict((m, int(sum(T0 <= B.tms[x["i0"]] < T1 for x in B.tr))) for m, B in Bs.items())}

        def eff(x):
            return {"n": int(len(x)), "helped_pct": round(float((x.eff > 0).mean()) * 100, 1) if len(x) else None, "median": round(float(x.eff.median()), 3) if len(x) else None,
                    "mean": round(float(x.eff.mean()), 3) if len(x) else None, "sum": round(float(x.eff.sum()), 2)}
        r["effect_on_the_trade_pct_of_book"] = {"all": eff(A), "h1": eff(A[A.half == 1]), "h2": eff(A[A.half == 2]), "twin": eff(A[A.twin]), "not_twin": eff(A[~A.twin]),
                                               "by_book": dict((m, eff(A[A.m == m])) for m in MARKETS), "by_cell": dict((c, eff(A[A.cell == c])) for c in cells)}
        lb = np.log1p(G.base)
        wk = []
        for w, x in A.groupby("week"):
            d = np.log1p(G.steps([(a.m, a.k, a.j) for a in x.itertuples()])) - lb
            wk.append((int(w), len(x), float(d[G.cut[0]:G.cut[1]].sum()) * 100, float(d[G.cut[1]:G.cut[2]].sum()) * 100))
        W = pd.DataFrame(wk, columns=["week", "n", "h1", "h2"])
        W["all"], W["first"] = W.h1 + W.h2, WEEK0 + W.week * 7 * DAY < MID
        rng = np.random.RandomState(SEED)
        rg = {}
        for k, x in (("h1", W[W["first"]]["all"].values), ("h2", W[~W["first"]]["all"].values), ("all", W["all"].values)):
            b = x[rng.randint(0, len(x), (10000, len(x)))].sum(axis=1)
            rg[k] = {"sum": round(float(x.sum()), 2), "p5": round(float(np.percentile(b, 5)), 2), "p95": round(float(np.percentile(b, 95)), 2), "weeks": len(x), "weeks_helped": int((x > 0).sum())}
        S = W.sort_values("all", ascending=False)
        date = lambda w: h171.jd(WEEK0 + w * 7 * DAY)[:10]           # noqa: E731
        r["group_log_gain_by_week_pct"] = {"range": rg, "best5": [[date(a.week), int(a.n), round(a.all, 2)] for a in S.head(5).itertuples()],
                                           "worst5": [[date(a.week), int(a.n), round(a.all, 2)] for a in S.tail(5).itertuples()]}
        s1 = np.cumprod(1 + G.steps(mine))
        v0 = np.cumprod(1 + G.base)
        L = []
        for x in gi["worst_30d"]:
            a, b = np.searchsorted(full, ms(x["from"])), np.searchsorted(full, ms(x["to"]))
            L.append([x["from"][:10], x["to"][:10], round((v0[b] / v0[a] - 1) * 100, 2), round((s1[b] / s1[a] - 1) * 100, 2), x["chg"]])
        r["h171_worst_30d_without_and_with"] = L
        res[name] = r
        if name == "primary":
            A2 = A.assign(alarm=[h171.jd(t) for t in A.t], acted=[h171.jd(Bs[m].tms[j]) for m, j in zip(A.m, A.j)]).drop(columns=["k", "j", "t"])
            A2.round(4).to_csv(os.path.join(OUT, "halvings.csv"), index=False)
        say(name, json.dumps(dict((k, r[k]) for k in ("halvings", "value", "beats_draws_pct", "pass"))))
    # ---- variant B: close instead of halve, through the engine
    s, nb, per = np.zeros(len(full)), 0, {}
    for m, B in Bs.items():
        ev = sorted({B.at(t) for t, src in al if T0 <= t < T1 and src != m and B.at(t) >= B.lo and B.at(t) + 1 < B.n})
        e, done = engine_run(B, ev, "close")
        nb += len(done)
        z = int(np.searchsorted(B.tms, T1)) - 1
        per[m] = [len(done), round((e[z] / B.eq[z] - 1) * 100, 2)]
        st = np.zeros(B.n)
        st[B.lo] = e[B.lo] / 10000.0 - 1
        st[B.lo + 1:] = e[B.lo + 1:] / e[B.lo:-1] - 1
        s[B.gi] += st / len(Bs)
    res["B_close_instead"] = {"closings": nb, "value": dict(zip(KEYS, np.round(G.read(s), 3).tolist())), "per_book_closings_and_end_equity_change_pct": per}
    say("B", json.dumps(res["B_close_instead"]))
    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    write_report(res)


WORDS = """
**In plain words.** Halving the other markets' shorts after an alarm was better than leaving them alone, in both halves. But
halving the same number of shorts at random times was better than leaving them alone too, in at least 99.5% of the draws,
and it usually helped MORE than waiting for an alarm: the rule beat only 22% of the random draws in the first half and 3%
in the second, where 95% was needed. So the gain comes from holding smaller bets in books that lose, not from the alarm.

**The ten worst months.** The rule made seven of them smaller, one was unchanged and two were slightly deeper. Only one
changed much (March to April 2020, -14.7% to -7.7%); the other nine moved by 2 points or less.

**Twins left out (variant A).** 448 halvings instead of 503, and weaker: it beat 4% of its own random draws in each half.
"""


def write_report(o):
    f = lambda x: "-" if x is None else "%+.2f" % x                # noqa: E731
    yn = lambda x: "yes" if x else "NO"                            # noqa: E731
    P, A, B, b = o["primary"], o["A_twins_left_out"], o["B_close_instead"], o["base"]
    c = o["check"]
    L = ["# H176: the cross-market rally alarm (history; registered 12 Dec 2026)", "",
         "**Check first, on H171's span: the books without the rule are H171's (gain, worst fall, trades; group; alarms): %s.** Group %+.2f%%, largest fall %.2f%% (H171 %+.2f%%, %.2f%%); %d alarms (H171 %d).%s" % (
             yn(c["same"]), c["group"]["change_pct"], c["group"]["worst_fall_pct"], c["group_h171"]["change_pct"], c["group_h171"]["worst_fall_pct"], sum(c["alarms"].values()), sum(c["alarms_h171"].values()),
             "" if c["same"] else " Books that differ (gain, worst fall, trades here / in H171): " + ("; ".join("%s %s / %s" % (SHORT[m], b_["here"], b_["h171"]) for m, b_ in c["books"].items() if not b_["same_as_h171"]) or "none")
             + ". The server's readings and bars were read later than the laptop's copy H171 used."), "",
         "**Result: %s**" % ("ALL SIX CELLS PASS. History can reject, never prove; a pass is only a reason to ask the owner about a paper book." if P["all_pass"]
                             else "it does NOT pass (%d of 6 cells). By the registered rule the idea is dropped and nothing is built." % sum(x for h in P["pass"].values() for x in h.values())), ""]
    L += [WORDS.strip(), ""] if WORDS.strip() else []
    L += ["## The pass conditions (primary: halve, twins count as \"other\")", "", "Verdict window %s to %s, cut at %s. The S&P book starts in Jan 2021." % tuple(x[:10] for x in (o["window"][0], o["window"][2], o["window"][1])), "",
          "| Half | Group as it is | With the rule | 1. Not worse | Largest fall as it is / with | 2. Shallower | Random draws: 5% / median / 95% | Rule better than | 3. At least 95% | All |", "|---|---|---|---|---|---|---|---|---|---|"]
    for h, n in (("h1", "first"), ("h2", "second")):
        q, v, d = P["pass"][h], P["value"], P["draws"][h + "_chg"]
        L.append("| %s | %s%% | %s%% | %s | %.2f%% / %.2f%% | %s | %s / %s / %s%% | %.1f%% of them | %s | %s |" % (n, f(b[h + "_chg"]), f(v[h + "_chg"]), yn(q["1_not_worse"]), b[h + "_fall"], v[h + "_fall"], yn(q["2_fall_shallower"]),
                 f(d["p5"]), f(d["median"]), f(d["p95"]), P["beats_draws_pct"][h + "_chg"], yn(q["3_beats_95pct_of_draws"]), yn(all(q.values()))))
    L += ["", "## Beside it", "", "| | Halvings | First half: change / fall | beats draws on change / on fall | Second half: change / fall | beats draws on change / on fall | Whole window: change / fall | beats draws |", "|---|---|---|---|---|---|---|---|"]
    L.append("| As they are | 0 | %s / %.2f%% | | %s / %.2f%% | | %s / %.2f%% | |" % (f(b["h1_chg"]), b["h1_fall"], f(b["h2_chg"]), b["h2_fall"], f(b["all_chg"]), b["all_fall"]))
    for n, r in (("The rule (halve, twins in)", P), ("A: twins left out", A)):
        v, q = r["value"], r["beats_draws_pct"]
        L.append("| %s | %d | %s / %.2f%% | %.1f%% / %.1f%% | %s / %.2f%% | %.1f%% / %.1f%% | %s / %.2f%% | %.1f%% / %.1f%% |" % (n, r["halvings"], f(v["h1_chg"]), v["h1_fall"], q["h1_chg"], q["h1_fall"], f(v["h2_chg"]), v["h2_fall"], q["h2_chg"], q["h2_fall"],
                 f(v["all_chg"]), v["all_fall"], q["all_chg"], q["all_fall"]))
    v = B["value"]
    L.append("| B: close instead of halve | %d closings | %s / %.2f%% | no draws | %s / %.2f%% | no draws | %s / %.2f%% | no draws |" % (B["closings"], f(v["h1_chg"]), v["h1_fall"], f(v["h2_chg"]), v["h2_fall"], f(v["all_chg"]), v["all_fall"]))
    for n, r in (("Rule", P), ("A", A)):
        d = r["draws_better_than_base_pct"]
        L.append("")
        L.append("%s: halving at random was better than leaving the books alone in %.1f%% of the draws in the first half and %.1f%% in the second. %d halvings found no place in %d draws. The fast arithmetic equals the engine's own resumed book to %.1e." % (
            n, d["h1_chg"], d["h2_chg"], r["halvings_dropped_in_all_draws"], o["draws"], r["engine_check_max_gap"]))
    L += ["", "B per book (closings, change of the book's equity at the end of the window against no rule): " + ", ".join("%s %d, %+.1f%%" % (SHORT[m], x[0], x[1]) for m, x in B["per_book_closings_and_end_equity_change_pct"].items()) + "."]
    t = P["acted"]
    L += ["", "## How often it acted", "", "%d alarms rang in the window; %d of them halved something: %d halvings in %d calendar weeks, %d of them on the alarm's twin." % (o["alarms_in_window"], t["alarms_that_acted"], P["halvings"], t["weeks"], t["twin"]), "",
          "| Market | Halvings on other books its alarms caused | Its own shorts halved | of its short trades | Helped | Median / mean, % of the book | Sum |", "|---|---|---|---|---|---|---|"]
    for m in MARKETS:
        e = P["effect_on_the_trade_pct_of_book"]["by_book"][m]
        L.append("| %s | %d | %d | %d | %s | %s / %s | %s |" % (SHORT[m], t["by_alarm_market"][m], t["by_book"][m], t["short_trades"][m], "-" if e["helped_pct"] is None else "%.0f%%" % e["helped_pct"], f(e["median"]), f(e["mean"]), f(e["sum"])))
    L += ["", "| Set | Halvings | Helped the trade | Median | Mean | Sum |", "|---|---|---|---|---|---|"]
    E = P["effect_on_the_trade_pct_of_book"]
    for n, e in [("all", E["all"]), ("first half", E["h1"]), ("second half", E["h2"]), ("the alarm's twin", E["twin"]), ("not the twin", E["not_twin"])] + [(k, x) for k, x in E["by_cell"].items()]:
        if e["n"]:
            L.append("| %s | %d | %.0f%% | %s | %s | %s |" % (n, e["n"], e["helped_pct"], f(e["median"]), f(e["mean"]), f(e["sum"])))
    g = P["group_log_gain_by_week_pct"]
    L += ["", "The effect is the change of the final result of that one trade, in % of the book, costs included.", "", "## Few weeks carry it", "",
          "| Part | Acted weeks | Weeks that helped | Group's log gain, % | 90% range from resampling the weeks |", "|---|---|---|---|---|"]
    for k, n in (("h1", "first half"), ("h2", "second half"), ("all", "both")):
        x = g["range"][k]
        L.append("| %s | %d | %d | %s | %s to %s |" % (n, x["weeks"], x["weeks_helped"], f(x["sum"]), f(x["p5"]), f(x["p95"])))
    L += ["", "Best weeks (Monday, halvings, log gain %): " + "; ".join("%s, %d, %+.2f" % tuple(x) for x in g["best5"]) + ". Worst: " + "; ".join("%s, %d, %+.2f" % tuple(x) for x in g["worst5"]) + ".", "",
          "## H171's ten worst 30-day falls, without and with the rule", "", "| From | To | As it was | With the rule |", "|---|---|---|---|"]
    L += ["| %s | %s | %.2f%% | %.2f%% |" % tuple(x[:4]) for x in P["h171_worst_30d_without_and_with"]]
    L += ["", "History only. It can reject, never prove; nothing here reaches the page, the signals, the vault or any member, and nothing here is a proven edge."]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    say("report written")


if __name__ == "__main__":
    if sys.argv[1:2] == ["prep"]:
        for g in sys.argv[2:]:
            cmd_prep(g)
    elif sys.argv[1:2] == ["run"]:
        cmd_run()
    elif sys.argv[1:2] == ["report"]:
        write_report(json.load(open(os.path.join(OUT, "results.json"), encoding="utf-8")))
    else:
        sys.exit(__doc__)
