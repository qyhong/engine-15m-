# -*- coding: utf-8 -*-
"""centred_mind -- H133: the trail Setups rule on BTC and ETH with every card at even odds at its USUAL reading.
A shadow MIND. PAPER ONLY. NOT passed.

Why (research/HYPOTHESES.md H133, 3 Dec 2026). CFG["even_prior"] (v4) sets each card's up and down intercepts level after
every fit, which gives even odds at a ZERO reading. Many readings are never negative (a level's strength, how near
resistance is), so such a card keeps a standing lean: live since 10 Nov the Support and resistance card (40% of the say
on BTC and ETH) leaned down on 99-100% of rows. H133 moved the intercepts so that each card is even at its training-
average reading instead, and on history the members' book (BTC 5.0 / ETH 3.0 joins) went from +44.0R to +72.9R, better
in both halves. History is not proof: the owner chose to run it forward on paper first ("Ok please" to "practice
first", 3 Dec 2026).

    the cards     the live engine's own weekly fits (prep["models"]), unchanged except the two intercepts: at each refit
                  x_bar = the average of every reading over that refit's own training rows (the rows the fit used, both
                  coins pooled, no look-ahead); intercept_up = c - d/2, intercept_down = c + d/2, d = (w_up - w_down) .
                  x_bar[the card's readings]; c, the level intercept even_prior leaves, and so the "neither" odds, stay.
    the trust     the live learner (leanprep.trust_tail) on the centred cards' own graded calls, over the last WINDOW
                  rows only (a loss older than that weighs less than 0.5 ** 12 under the 10-day half-life), then the
                  live mixing unchanged (voting cards, the cap, silent cards, the cap, model.mix).
    the book      `m_centred_trail`: shadows.run with the trail Setups rule ({"trail": True, "early": True}, the rule
                  of b_trail_setups) on those odds, BTC and ETH, $10,000 each; it starts flat at its first live bar.

It never reaches the page's Setups, the signals or the vault (setups.BOOK / signals.BOOK / setups_voice name other
books; tests/test_centred_mind.py). shadows.advance calls `advance` after every other book, inside a try/except; this
module writes only its own book (sst["books"][NAME]), its start record and its cache of training averages.
Verdict (forward only): nothing is read before 30 closed trades; then the scoreboard's row, and beside it b_trail_setups
over the same days.
"""
import hashlib
import time

import numpy as np
import pandas as pd

from . import leanprep, model

NAME = "m_centred_trail"
HYPOTHESIS = "H133"
LABEL = "NOT passed, paper only"
TITLE = ("Centred-lean mind (H133): the trail rule on BTC and ETH with every card even at its usual reading. "
         "NOT passed, paper only")
ASSETS = ("BTCUSDT", "ETHUSDT")
RULE = {"trail": True, "early": True}
YARD = "b_trail_setups"
WINDOW = 12000                       # rows of trust history (125 days); 12.5 half-lives of 960
NEEDS = ("models", "X", "ready", "y", "res", "cfg", "times", "px", "ev")


def centre(W, xbar_cols):
    """One card's fit with the registered intercepts: even odds between up and down at the training-average reading."""
    W = np.array(W, dtype=float, copy=True)
    if W.shape[1] <= 1:                                          # the base voice reads nothing: unchanged
        return W
    c = 0.5 * (W[0, 0] + W[1, 0])                                # what even_prior leaves (both equal already)
    d = float((W[0, 1:] - W[1, 1:]) @ np.asarray(xbar_cols, dtype=float))
    W[0, 0], W[1, 0] = c - d / 2.0, c + d / 2.0
    return W


def _floor(prep, cfg):
    times = prep["times"]
    b = int(prep.get("birth_idx", 0))
    f = int(times.searchsorted(pd.Timestamp(cfg.get("train_floor", cfg["birth"]), tz="UTC")))
    return min(f, b)


def training_mean(prep, assets, s, cfg):
    """The average reading over the training rows of the refit at session s (exactly the rows the fit used)."""
    H, span, step = cfg["horizon"], cfg["train_days"] * 96, cfg["train_step"]
    rows = np.arange(max(_floor(prep, cfg), s - H - span + 1), s - H + 1, step)
    tot, cnt = None, 0
    for a in assets:
        sel = rows[np.asarray(prep["ready"][a])[rows] & (np.asarray(prep["y"][a])[rows] >= 0)]
        if len(sel):
            xs = np.asarray(prep["X"][a][sel], dtype=float).sum(axis=0)
            tot = xs if tot is None else tot + xs
            cnt += len(sel)
    return None if not cnt else tot / cnt


def odds(prep, assets, n, cache=None, window=WINDOW):
    """The mind's odds for every market at sessions r0 .. n-1, r0 = max(n - window, the first row with a model).
    cache: {fit_key: training mean as a list} kept between steps. -> (r0, {asset: (n - r0, 3)})."""
    missing = [k for k in NEEDS if k not in prep]
    if missing:
        raise KeyError("the prep has no %s" % ", ".join(missing))
    cfg, times = prep["cfg"], prep["times"]
    tms = (np.asarray(times.asi8) // 10 ** 6).astype(np.int64)
    every = cfg["refit_every"]
    models = [m for m in prep["models"] if m[0] + every > max(n - window, 0) and m[0] < n]
    if not models:
        raise ValueError("no fitted cards in the window")
    r0 = max(n - window, int(models[0][0]), int(prep.get("lean_lo", prep.get("birth_idx", 0))))
    cache = {} if cache is None else cache
    V = len(model.VOICES)
    probs = dict((a, np.full((n - r0, V, 3), np.nan)) for a in assets)
    for s, fitted, _rows in models:
        lo_c, hi_c = max(int(s), r0), min(int(s) + every, n)
        if lo_c >= hi_c:
            continue
        key = fit_key(tms, int(s), fitted, _rows)
        xbar = np.asarray(cache[key]) if key in cache else training_mean(prep, assets, int(s), cfg)
        if xbar is None:
            continue
        cache[key] = [float(x) for x in xbar]
        for vi, v in enumerate(model.VOICES):
            cols = model._COLS[v]
            W = centre(fitted[v], xbar[cols]) if cols else fitted[v]
            for a in assets:
                pr = model.predict(W, np.asarray(prep["X"][a][lo_c:hi_c])[:, cols])
                pr[~np.asarray(prep["ready"][a])[lo_c:hi_c]] = np.nan
                probs[a][lo_c - r0:hi_c - r0, vi] = pr
    tails = dict((a, leanprep.Tail(p, r0, n)) for a, p in probs.items())
    trust = leanprep.trust_tail(tails, prep["y"], prep["res"], cfg, r0, n)
    if cfg.get("voting"):
        votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in model.VOICE_NAMES])
        trust = trust * votes
        trust = trust / trust.sum(axis=1, keepdims=True)
    trust = model.cap_shares(trust, cfg.get("trust_cap"))
    out = {}
    for a in assets:
        Xa = np.asarray(prep["X"][a][r0:n])
        speaks = np.stack([(np.abs(Xa[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v] else np.zeros(n - r0, bool)
                           for v in model.VOICE_NAMES], axis=1)
        w = trust * speaks
        tot = w.sum(axis=1, keepdims=True)
        w = np.where(tot > 0, w / np.where(tot > 0, tot, 1.0), trust)
        w = model.cap_shares(w, cfg.get("trust_cap"))
        out[a] = model.mix(probs[a], w)
    keep = set(fit_key(tms, int(m[0]), m[1], m[2]) for m in models)   # only the averages the window still needs
    for k in [k for k in cache if k not in keep]:
        del cache[k]
    return r0, out


def fit_key(tms, s, fitted, rows):
    """The cache key of one refit's training mean: its session time, its row count and a hash of its fitted cards, so a
    refit made again on other rows (a rebuilt evidence store) never reuses an old mean."""
    h = hashlib.sha1()
    for v in sorted(fitted):
        h.update(np.ascontiguousarray(np.asarray(fitted[v], dtype=float)).tobytes())
    return "%d:%d:%s" % (int(tms[s]), int(rows), h.hexdigest()[:16])


def _start(books, a, tms, lo):
    last = ((books.get(a) or {}).get("mind") or {}).get("last_ms")
    return int(lo) if last is None else int(np.searchsorted(tms, int(last), side="right"))


def advance(prep, group, assets, lo, n, sst, cfg=None, mains_before=None, log=None):
    """Advance the mind's book on BTC and ETH to session n-1 (changes only sst["books"][NAME], its start record and
    sst["centred_mind"]["xbar"]). A market seen for the first time starts flat at session lo. -> {(NAME, asset): trades}"""
    from . import data, shadows                                  # shadows imports this module: late import
    from .config import CFG
    mine = [a for a in assets if a in ASSETS]
    if not mine or any(k not in prep for k in NEEDS):            # a prep without the fitted cards (a replay, a test):
        return {}                                                # nothing to run, and the state is not touched
    say = log or (lambda *_: None)
    t0 = time.perf_counter()
    times = prep["times"]
    tms = data.to_ms(times)
    books = sst.setdefault("books", {}).setdefault(NAME, {})
    start = dict((a, _start(books, a, tms, lo)) for a in mine)
    todo = [a for a in mine if start[a] < n]
    if not todo:
        return {}
    mem = sst.setdefault("centred_mind", {})
    cache = mem.get("xbar") if isinstance(mem.get("xbar"), dict) else {}
    r0, od = odds(prep, list(assets) if set(ASSETS) <= set(assets) else mine, n, cache=cache)
    mem["xbar"] = cache
    closed, said = {}, []
    for a in todo:
        try:
            s0 = max(start[a], r0)
            inp = shadows.book_inputs(prep, a)
            full = np.full((len(inp["px"]["close"]), 3), np.nan)
            full[r0:n] = od[a]
            aux = shadows.aux_from_ev(prep["ev"][a], inp["px"])
            tgt = aux["targets"]
            old = books.get(a)
            b = shadows.run(inp["px"], full, inp["shock"], inp["tide"], inp["unit"],
                            shadows.asset_cfg(a, dict(cfg or prep["cfg"])), s0, n, state=old, bias=inp["bias"],
                            guard=inp["guard"], rule=dict(RULE), aux=aux, times_ms=tms,
                            row_of=lambda k, tgt=tgt: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float))
            st = b["state"]
            lead = od[a][-1, 1] - od[a][-1, 2]
            st["mind"] = {"last_ms": int(tms[n - 1]), "lead_pts": None if lead != lead else round(float(lead) * 100, 2)}
            if old is None:                                      # its first live bar
                yb = ((sst.get("books") or {}).get(YARD) or {}).get(a) or {}
                sst.setdefault("late_starts", {}).setdefault(NAME, {})[a] = {
                    "ms": int(tms[s0]), "utc": str(times[s0] + pd.Timedelta(milliseconds=CFG["bar_ms"]))[:16],
                    "yard": YARD, "main_eq": float(yb.get("equity_marked", yb.get("eq", 10000.0)))}
            books[a] = st
            if len(b["trades"]):
                closed[(NAME, a)] = b["trades"]
            said.append("%s %s (Lead %s)" % (a, {1: "LONG", -1: "SHORT"}.get(st.get("pos", 0), "FLAT"),
                                             st["mind"]["lead_pts"]))
        except Exception as e:
            say("%s: %s failed on %s: %r" % (group, NAME, a, e))
    say("%s: %s (%s, paper) %.3fs: %s" % (group, NAME, HYPOTHESIS, time.perf_counter() - t0, ", ".join(said)))
    return closed


def view_extra(st):
    """What the page view of one market's book adds to shadows.asset_view."""
    m = (st or {}).get("mind") or {}
    return {"label": LABEL, "centred_lead_pts": m.get("lead_pts")}
