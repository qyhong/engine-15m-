# -*- coding: utf-8 -*-
"""dial_mind -- H172: the centred trail mind on BTC and ETH with a confidence dial on its Lead. A shadow MIND. PAPER
ONLY. NOT passed.

Why (research/HYPOTHESES.md H172, 12 Dec 2026). After the 5 Dec low the Lead stayed short through a 23% bounce while its
strong calls went from mostly right to mostly wrong, and nothing made it speak more quietly. The owner approved
"Confidence dial: if its recent 'sure' calls were wrong, it trusts itself less. Paper copy first." The history test is
research/out/h172_confidence_dial/report.md; this book runs forward whatever that says.

    the odds      exactly centred_mind's (the live fits, centred intercepts, the live learner, the cap as live).
    the dial      one number k per coin and 15-minute close, 0.25 to 1 (`dial`): a strong call is a session whose UNDIALLED
                  Lead is 5 points or more either way; the first one of a UTC day (by the bar's open time) is counted; the
                  engine's own grade (labels.triple_barrier) is used from session call + res on, the bar at which the
                  grader knows it, never earlier; NEITHER counts for nothing. R and W are the right and the wrong ones,
                  each weighing half as much every 192 sessions. k = 1 while R + W < 2 or W <= R, else
                  max(0.25, 2R / (R + W)).
    the Lead      k x Lead: what k takes off comes off one side and goes to the other, P(neither) stays (`turn`).
    the book      `m_dial_trail`: shadows.run, read only, under the trail Setups rule ({"trail": True, "early": True}),
                  BTC and ETH, $10,000 each. It starts flat at its first live bar.

The dial is worked out again every step from the mind's own window of centred_mind.WINDOW rows (62 half-lives) and kept
nowhere; each book record only notes, under "dial", what it was and how often it was below 1.
It never reaches the page's Setups, the signals or the vault (setups.BOOK / signals.BOOK / setups_voice name other books;
tests/test_dial_mind.py). shadows.advance calls `advance` after every other book, inside a try/except, after
m_centred_trail, whose readings-times-weights (centred_mind.SHARE) and training averages it reuses without writing them.
This module writes only its own book (sst["books"][NAME]) and its own start record (sst["late_starts"][NAME]).
No verdict before 30 closed trades in BOTH books, or 12 Jun 2027 (H172); "ahead" there is not a proven edge.
"""
import numpy as np

from . import centred_mind, labels

NAME = "m_dial_trail"
TWIN = centred_mind.NAME                 # the same odds without the dial, the book it is read against
HYPOTHESIS = "H172"
LABEL = "NOT passed, paper only"
TITLE = ("Confidence-dial mind (H172): the centred trail rule on BTC and ETH, its Lead turned down while its recent "
         "strong calls were mostly wrong. NOT passed, paper only")
ASSETS = centred_mind.ASSETS
RULE = dict(centred_mind.RULE)
YARD = centred_mind.YARD
META = "dial"                            # this module's own key in each book record (run() never reads it)

STRONG = 0.05                            # a strong call: the undialled Lead at or beyond 5 points
HALF_LIFE = 192                          # sessions (two days)
MIN_SCORE = 2.0                          # R + W below this: too little recent evidence, the dial stays at 1
FLOOR = 0.25
DAY_MS = 86400000

_LAST = {}                               # one step's dials, from mind_odds to advance; never saved


# ------------------------------------------------------------------ the rule (research/h172_confidence_dial.py uses it too)
def counted_calls(edge, y, res, tms):
    """One coin's counted calls over the rows given (edge = P(up) - P(down) before any dial, row i = session i): the
    first strong call of each UTC day, if it was graded up or down by the last row.
    -> (call rows, rows at which each grade is known, right?), in call order."""
    edge, y, res = np.asarray(edge, dtype=float), np.asarray(y), np.asarray(res).astype(np.int64)
    strong = np.flatnonzero(np.isfinite(edge) & (np.abs(edge) >= STRONG))
    _d, first = np.unique(np.asarray(tms, dtype=np.int64)[strong] // DAY_MS, return_index=True)
    k = strong[first]                                            # chosen before the grade is looked at
    k = k[((y[k] == labels.UP) | (y[k] == labels.DOWN)) & (k + res[k] < len(edge))]
    return k, k + res[k], (edge[k] > 0) == (y[k] == labels.UP)


def scores(known, right, m, half=HALF_LIFE):
    """The time-decayed right and wrong scores at rows 0 .. m-1: a call weighs 0.5 ** (age / half) from the row `known`
    on (age 0 there) and nothing before it. -> (R, W)"""
    fade = 0.5 ** (np.arange(m) / float(half))
    R, W = np.zeros(m), np.zeros(m)
    for t, ok in zip(known, right):
        (R if ok else W)[t:] += fade[:m - t]
    return R, W


def k_of(R, W):
    """The dial: 1 with too little recent evidence or no more wrong than right; else 2R / (R + W), never below FLOOR."""
    tot = R + W
    low = (tot >= MIN_SCORE) & (W > R)
    return np.where(low, np.maximum(FLOOR, 2.0 * R / np.where(low, tot, 1.0)), 1.0)


def dial(edge, y, res, tms, half=HALF_LIFE):
    """-> (k, R, W, (calls, known, right)) for one coin over the rows given."""
    calls = counted_calls(edge, y, res, tms)
    R, W = scores(calls[1], calls[2], len(np.asarray(edge)), half)
    return k_of(R, W), R, W, calls


def turn(odds, k):
    """The dialled odds: the Lead becomes k x Lead, P(neither) unchanged (a row with k = 1 is the same to the last bit)."""
    out = np.array(odds, dtype=float, copy=True)
    off = (1.0 - np.asarray(k)) * (out[:, labels.UP] - out[:, labels.DOWN]) / 2.0
    out[:, labels.UP] -= off
    out[:, labels.DOWN] += off
    return out


# ------------------------------------------------------------------ the mind
def odds(prep, assets, n, window=None, share=None, cache=None, info=None):
    """centred_mind.odds with each coin's own dial applied. info: a dict that receives {asset: {"k", "R", "W", "edge"}}
    per row. -> (r0, {asset: (n - r0, 3)})"""
    from . import data
    r0, od = centred_mind.odds(prep, assets, n, cache=cache,
                               window=centred_mind.WINDOW if window is None else window, share=share)
    tms = data.to_ms(prep["times"])[r0:n]
    out = {}
    for a in assets:
        edge = od[a][:, labels.UP] - od[a][:, labels.DOWN]
        k, R, W, _calls = dial(edge, np.asarray(prep["y"][a])[r0:n], np.asarray(prep["res"][a])[r0:n], tms)
        out[a] = turn(od[a], k)
        if info is not None:
            info[a] = {"k": k, "R": R, "W": W, "edge": edge}
    return r0, out


def mind_odds(prep, over, n, sst, share):
    """centred_mind.advance's hook. The training averages are read from the centred mind's cache (it ran earlier in
    this step) into a private copy: nothing of that mind's is written."""
    mem = (sst.get("centred_mind") or {}).get("xbar")
    cache = dict(mem) if isinstance(mem, dict) else {}
    info = {}
    r0, od = odds(prep, over, n, share=share, cache=cache, info=info)
    _LAST.clear()
    _LAST.update(r0=int(r0), n=int(n), dial=info)
    return r0, od


def _utc(ms):
    import pandas as pd
    return None if ms is None else str(pd.Timestamp(int(ms), unit="ms", tz="UTC"))[:16]


def advance(prep, group, assets, lo, n, sst, cfg=None, mains_before=None, log=None):
    """Advance the mind's book on BTC and ETH to session n-1 (changes only sst["books"][NAME] and its start record).
    -> {(NAME, asset): trades}"""
    import sys
    from . import data
    from .config import CFG
    before = dict((a, dict(st)) for a, st in (((sst.get("books") or {}).get(NAME)) or {}).items()
                  if isinstance(st, dict))
    _LAST.clear()
    closed = centred_mind.advance(prep, group, assets, lo, n, sst, cfg=cfg, mains_before=mains_before, log=log,
                                  mind=sys.modules[__name__])
    books = (sst.get("books") or {}).get(NAME) or {}
    if not books or "times" not in prep:
        return closed
    tms = data.to_ms(prep["times"])
    for a, st in books.items():
        if (st.get("mind") or {}).get("last_ms") != int(tms[n - 1]):   # not advanced in this call (failed, another group)
            continue
        old = before.get(a)
        rec = dict((old or {}).get(META) or {"sessions": 0, "below_one": 0, "lowest": 1.0, "first_below_utc": None})
        was = ((old or {}).get("mind") or {}).get("last_ms")
        s0 = int(lo) if was is None else int(np.searchsorted(tms, int(was), side="right"))
        d = (_LAST.get("dial") or {}).get(a)
        if d is not None and _LAST.get("n") == int(n):
            r0 = _LAST["r0"]
            a0 = max(s0, r0)
            ok = np.isfinite(d["edge"][a0 - r0:])                # sessions on which the mind had a Lead at all
            k = d["k"][a0 - r0:]
            low = np.flatnonzero(ok & (k < 1.0))
            rec["sessions"] = int(rec["sessions"]) + int(ok.sum())
            rec["below_one"] = int(rec["below_one"]) + int(len(low))
            if len(low):
                rec["lowest"] = round(min(float(rec["lowest"]), float(k[low].min())), 4)
                if rec.get("first_below_utc") is None:
                    rec["first_below_utc"] = _utc(int(tms[a0 + low[0]]) + CFG["bar_ms"])
            e = float(d["edge"][-1])
            rec.update(k=round(float(d["k"][-1]), 4), right=round(float(d["R"][-1]), 4),
                       wrong=round(float(d["W"][-1]), 4), lead_before_pts=None if e != e else round(e * 100, 2))
        st[META] = rec
        st["opened_utc"] = _utc(st.get("t_in_ms")) if st.get("pos") else None
        st["as_of_utc"] = _utc(int(tms[n - 1]) + CFG["bar_ms"])
        if old is None:                                          # its first live bar: what the twin stood at then
            tw = ((sst.get("books") or {}).get(TWIN) or {}).get(a) or {}
            ls = sst.setdefault("late_starts", {}).setdefault(NAME, {}).setdefault(a, {})
            ls.update(twin=TWIN, twin_eq=tw.get("equity_marked", tw.get("eq")),
                      twin_trades=(tw.get("stats") or {}).get("n"), twin_open=bool(tw.get("pos")))
    return closed


def view_extra(st):
    """What the page view of one market's book adds to shadows.asset_view."""
    m, d = (st or {}).get("mind") or {}, (st or {}).get(META) or {}
    return {"label": LABEL, "dial": d.get("k"), "lead_before_dial_pts": d.get("lead_before_pts"),
            "dialled_lead_pts": m.get("lead_pts"), "as_of_utc": (st or {}).get("as_of_utc")}
