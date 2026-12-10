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

Since think15-v5.2.18 (H152): engine15/old_lead_mind.py is this mind with other intercepts and runs through `advance`
and `odds` here; the readings-times-weights both need are taken once a step (`_linear`, SHARE); and each book's own
"mind" record keeps every setup's opening Lead and R (`note_setups`) for research/h152_read.py.

Since think15-v5.2.19 (H156): engine15/nocap_mind.py is this mind with the trust cap left out of its own mixing. `odds`
has the switch `cap` (default True: the cap as CFG["trust_cap"] sets it, exactly as before), and `advance` lets a mind
module bring its own odds (`mind_odds`). Nothing changes for this mind or for m_old_lead_trail.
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
    """One card's fit with the registered intercepts: even odds between up and down at the training-average reading
    (model.centre_intercepts, the one rule the live engine uses too once CFG["centred_prior_groups"] names a group)."""
    return model.centre_intercepts(W, xbar_cols)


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


SHARE = {}                                                       # one step's _linear, for the minds built on the same fits


def _linear(prep, assets, n, r0, models, keys, share=None):
    """What every mind built on these fits has in common, whatever its intercepts: per market the readings times each
    card's weights over rows r0 .. n-1 (NaN where the market has no evidence) and which cards speak. The readings are
    read once here. share: a one-slot memo (SHARE in a live step) so that the second mind of a step neither reads nor
    multiplies them again; keyed by the prep, the bar, the window, the markets and every fit; never saved."""
    every = prep["cfg"]["refit_every"]
    key = (id(prep["X"]), int(n), int(r0), tuple(assets), tuple(keys))
    if share is not None and share.get("key") == key:
        return share["lin"], share["speaks"]
    V = len(model.VOICES)
    lin, speaks = {}, {}
    for a in assets:
        Xa = np.asarray(prep["X"][a][r0:n])
        ready = np.asarray(prep["ready"][a])[r0:n]
        z = np.full((n - r0, V, 2), np.nan)
        for s, fitted, _rows in models:
            lo_c, hi_c = max(int(s), r0) - r0, min(int(s) + every, n) - r0
            if lo_c >= hi_c:
                continue
            for vi, v in enumerate(model.VOICES):
                z[lo_c:hi_c, vi] = Xa[lo_c:hi_c][:, model._COLS[v]] @ np.asarray(fitted[v], dtype=float)[:, 1:].T
        z[~ready] = np.nan
        lin[a] = z
        speaks[a] = np.stack([(np.abs(Xa[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v]
                              else np.zeros(n - r0, bool) for v in model.VOICE_NAMES], axis=1)
    if share is not None:
        share.clear()
        share.update(key=key, lin=lin, speaks=speaks)
    return lin, speaks


def odds(prep, assets, n, cache=None, window=WINDOW, intercepts=None, share=None, cap=True, info=None):
    """The mind's odds for every market at sessions r0 .. n-1, r0 = max(n - window, the first row with a model).
    cache: {fit_key: training mean as a list} kept between steps. intercepts: None = the centred ones (`centre`, at
    each refit's training-average reading); or f(W) -> W for a mind that sets them without that average
    (engine15/old_lead_mind.py). share: see _linear.
    cap (H156): True, the default, mixes exactly as the live engine does (both model.cap_shares calls under
    CFG["trust_cap"]); False skips both calls, so the shares stay as learned (the learner's floor is untouched): only
    engine15/nocap_mind.py asks for that. info: a dict that receives {asset: the largest share one card holds in each
    row's final mixing}; it changes nothing. -> (r0, {asset: (n - r0, 3)})."""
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
    keys = [fit_key(tms, int(m[0]), m[1], m[2]) for m in models]
    lin, speaks_of = _linear(prep, assets, n, r0, models, keys, share)
    probs = dict((a, np.full((n - r0, V, 3), np.nan)) for a in assets)
    for (s, fitted, _rows), key in zip(models, keys):
        lo_c, hi_c = max(int(s), r0), min(int(s) + every, n)
        if lo_c >= hi_c:
            continue
        xbar = None
        if intercepts is None:
            xbar = np.asarray(cache[key]) if key in cache else training_mean(prep, assets, int(s), cfg)
            if xbar is None:
                continue
            cache[key] = [float(x) for x in xbar]
        for vi, v in enumerate(model.VOICES):
            cols = model._COLS[v]
            if intercepts is not None:
                W = intercepts(fitted[v])
            else:
                W = centre(fitted[v], xbar[cols]) if cols else fitted[v]
            b = np.asarray(W, dtype=float)[:, 0]
            for a in assets:                                     # model.predict(W, X[:, cols]): the product is _linear's
                probs[a][lo_c - r0:hi_c - r0, vi] = model._probs(b + lin[a][lo_c - r0:hi_c - r0, vi])
    tails = dict((a, leanprep.Tail(p, r0, n)) for a, p in probs.items())
    trust = leanprep.trust_tail(tails, prep["y"], prep["res"], cfg, r0, n)
    if cfg.get("voting"):
        votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in model.VOICE_NAMES])
        trust = trust * votes
        trust = trust / trust.sum(axis=1, keepdims=True)
    if cap:
        trust = model.cap_shares(trust, cfg.get("trust_cap"))
    out = {}
    for a in assets:
        w = trust * speaks_of[a]
        tot = w.sum(axis=1, keepdims=True)
        w = np.where(tot > 0, w / np.where(tot > 0, tot, 1.0), trust)
        if cap:
            w = model.cap_shares(w, cfg.get("trust_cap"))
        if info is not None:
            info[a] = np.asarray(w, dtype=float).max(axis=1)
        out[a] = model.mix(probs[a], w)
    if intercepts is None:
        for k in [k for k in cache if k not in set(keys)]:       # only the averages the window still needs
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


SETUPS_KEPT = 1000                   # closed setups kept per market in the book's own record (H152's read needs them)


def note_setups(old, st, trades, full, tms, s0, r0, n):
    """H152 (8 Dec 2026): what the read needs, kept in the paper book's own "mind" record and nowhere else: for every
    setup the mind's Lead, in points in the setup's direction, at the close that decided the entry, and its R once it
    is closed. shadows.run is not touched: the deciding close is the last bar that opened before the entry time (an
    early entry is stamped at that close; a fill at an open was decided at the close before it), and its Lead is read
    from the very odds this call's run() decided on (rows s0 .. n-1) or, for the one close a step earlier, from the
    value that step kept ("last_lead"). Anything older is not recomputed: None.
    -> (the open setup's record or None, the closed setups' records)"""
    prev = (old or {}).get("mind") or {}
    was, kept = prev.get("open"), list(prev.get("setups") or [])

    def lead_at(t_in_ms, side):
        if t_in_ms is None:
            return None
        k = int(np.searchsorted(tms, int(t_in_ms), side="left")) - 1
        if s0 <= k < n and k >= r0:
            v = (full[k, 1] - full[k, 2]) * 100.0
        elif k >= 0 and prev.get("last_ms") == int(tms[k]) and prev.get("last_lead") is not None:
            v = prev["last_lead"]
        else:
            return None
        return None if v != v else float(side * v)

    def known(t_in_ms, side):
        if isinstance(was, dict) and was.get("t_in_ms") == t_in_ms and was.get("side") == side:
            return was.get("lead_pts")
        return lead_at(t_in_ms, side)
    for t in trades.itertuples(index=False):
        side, t_in = int(t.side), None if t.t_in_ms is None or t.t_in_ms != t.t_in_ms else int(t.t_in_ms)
        r = float(t.r_mult)
        kept.append({"t_in_ms": t_in, "t_out_ms": None if t.t_out_ms != t.t_out_ms else int(t.t_out_ms), "side": side,
                     "lead_pts": known(t_in, side), "r": None if r != r else r, "why_in": t.why_in,
                     "why_out": t.why_out})
    now = None
    if st.get("pos"):
        side, t_in = int(st["pos"]), st.get("t_in_ms")
        now = {"t_in_ms": t_in, "side": side, "lead_pts": known(t_in, side)}
    return now, kept[-SETUPS_KEPT:]


def advance(prep, group, assets, lo, n, sst, cfg=None, mains_before=None, log=None, mind=None):
    """Advance the mind's book on BTC and ETH to session n-1 (changes only sst["books"][NAME], its start record and
    sst["centred_mind"]["xbar"]). A market seen for the first time starts flat at session lo. -> {(NAME, asset): trades}
    mind: None = this module's mind; or a module built the same way with intercepts of its own (old_lead_mind: NAME,
    HYPOTHESIS, ASSETS, RULE, YARD, intercepts(cfg) -> f(W)); it keeps no cache and writes only its own book. A mind
    module with `mind_odds(prep, over, n, sst, share) -> (r0, {asset: odds})` brings its own odds instead (nocap_mind)."""
    from . import data, shadows                                  # shadows imports this module: late import
    from .config import CFG
    NAME, HYPOTHESIS, ASSETS, RULE, YARD = ((globals() if mind is None else vars(mind))[k]
                                            for k in ("NAME", "HYPOTHESIS", "ASSETS", "RULE", "YARD"))
    mine = [a for a in assets if a in ASSETS]
    if not mine or any(k not in prep for k in NEEDS):            # a prep without the fitted cards (a replay, a test):
        return {}                                                # nothing to run, and the state is not touched
    say = log or (lambda *_: None)
    t0 = time.perf_counter()
    times = prep["times"]
    tms = data.to_ms(times)
    start = dict((a, _start((sst.get("books") or {}).get(NAME) or {}, a, tms, lo)) for a in mine)
    todo = [a for a in mine if start[a] < n]
    if not todo:
        return {}
    over = list(assets) if set(ASSETS) <= set(assets) else mine
    if mind is None:
        mem = sst.setdefault("centred_mind", {})
        cache = mem.get("xbar") if isinstance(mem.get("xbar"), dict) else {}
        r0, od = odds(prep, over, n, cache=cache, share=SHARE)
        mem["xbar"] = cache
    elif hasattr(mind, "mind_odds"):
        r0, od = mind.mind_odds(prep, over, n, sst, SHARE)
    else:
        r0, od = odds(prep, over, n, intercepts=mind.intercepts(prep["cfg"]), share=SHARE)
    books = sst.setdefault("books", {}).setdefault(NAME, {})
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
            st["mind"] = {"last_ms": int(tms[n - 1]), "lead_pts": None if lead != lead else round(float(lead) * 100, 2),
                          "last_lead": None if lead != lead else float(lead) * 100.0}
            st["mind"]["open"], st["mind"]["setups"] = note_setups(old, st, b["trades"], full, tms, s0, r0, n)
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
