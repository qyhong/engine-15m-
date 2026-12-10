# -*- coding: utf-8 -*-
"""nocap_mind -- H156: the centred trail mind on BTC and ETH with NO trust cap. A shadow MIND. PAPER ONLY. NOT passed.

Why (research/HYPOTHESES.md H156, 9 Dec 2026). The 40% trust cap (CFG["trust_cap"], v5.2) is the owner's choice, not
the result of a test, and the before-and-after grading written for it cannot honestly be made any more. H156 replaces
it with a twin, forward on paper: CAP = `m_centred_trail`, NO CAP = this mind. The owner, 9 Dec 2026: "Yes build it".

    the cards     exactly centred_mind's (the live fits, centred intercepts, the same training averages).
    the trust     the live learner on the same graded calls over the same WINDOW (its floor untouched). The ONE
                  difference: both model.cap_shares calls of the mixing are skipped (centred_mind.odds, cap=False), so
                  a card keeps the share it learned. The live engine and every other mind keep the cap.
    the book      `m_nocap_trail`: shadows.run, read only, under the trail Setups rule ({"trail": True, "early": True}),
                  BTC and ETH, $10,000 each. It starts flat at its first live bar; only m_centred_trail's trades opened
                  from that bar on are paired with it (the start record keeps that book's equity and trade count then).

It never reaches the page's Setups, the signals or the vault (setups.BOOK / signals.BOOK / setups_voice name other
books; tests/test_nocap_mind.py). shadows.advance calls `advance` after every other book, inside a try/except, after
m_centred_trail, whose readings-times-weights (centred_mind.SHARE) and training averages it reuses without writing them.
This module writes only its own book (sst["books"][NAME]) and its own start record (sst["late_starts"][NAME]).
Each book record keeps `stop`, `opened_utc` and `as_of_utc`, and under "nocap" how often one card held more than 40%.
No verdict before 30 closed trades in BOTH books and 10 days apart (H156); "ahead" there is not a proven edge.
"""
import numpy as np

from . import centred_mind

NAME = "m_nocap_trail"
TWIN = centred_mind.NAME                 # CAP, the book it is read against
HYPOTHESIS = "H156"
LABEL = "NOT passed, paper only"
TITLE = "No-cap mind (H156): the centred trail rule on BTC and ETH with no trust cap. NOT passed, paper only"
ASSETS = centred_mind.ASSETS
RULE = dict(centred_mind.RULE)
YARD = centred_mind.YARD
CAP_LINE = 0.40                          # H156's description line: sessions in which the leader held more than 40%
META = "nocap"                           # this module's own key in each book record (run() never reads it)

_LAST = {}                               # one step's leader shares, from mind_odds to advance; never saved


def odds(prep, assets, n, window=None, share=None, cache=None, info=None):
    """The mind's odds at sessions r0 .. n-1: centred_mind.odds with the cap left out. -> (r0, {asset: (n - r0, 3)})"""
    return centred_mind.odds(prep, assets, n, cache=cache,
                             window=centred_mind.WINDOW if window is None else window, share=share, cap=False,
                             info=info)


def mind_odds(prep, over, n, sst, share):
    """centred_mind.advance's hook. The training averages are read from the centred mind's cache (it ran earlier in
    this step) into a private copy: nothing of that mind's is written, and an average it does not hold is worked out
    here and not kept."""
    mem = (sst.get("centred_mind") or {}).get("xbar")
    cache = dict(mem) if isinstance(mem, dict) else {}
    info = {}
    r0, od = odds(prep, over, n, share=share, cache=cache, info=info)
    _LAST.clear()
    _LAST.update(r0=int(r0), n=int(n), lead=info)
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
        m = st.get("mind") or {}
        if m.get("last_ms") != int(tms[n - 1]):                  # not advanced in this call (failed, or another group)
            continue
        old = before.get(a)
        rec = dict((old or {}).get(META) or {"sessions": 0, "leader_above_cap": 0})
        was = ((old or {}).get("mind") or {}).get("last_ms")
        s0 = int(lo) if was is None else int(np.searchsorted(tms, int(was), side="right"))
        lead = (_LAST.get("lead") or {}).get(a)
        if lead is not None and _LAST.get("n") == int(n):
            r0 = _LAST["r0"]
            seg = np.asarray(lead[max(s0, r0) - r0:n - r0], dtype=float)
            seg = seg[np.isfinite(seg)]
            rec["sessions"] = int(rec["sessions"]) + int(len(seg))
            rec["leader_above_cap"] = int(rec["leader_above_cap"]) + int((seg > CAP_LINE + 1e-9).sum())
            rec["leader_share"] = None if not len(seg) else round(float(seg[-1]), 4)
        st[META] = rec
        st["opened_utc"] = _utc(st.get("t_in_ms")) if st.get("pos") else None
        st["as_of_utc"] = _utc(int(tms[n - 1]) + CFG["bar_ms"])
        if old is None:                                          # its first live bar: what CAP stood at then
            tw = ((sst.get("books") or {}).get(TWIN) or {}).get(a) or {}
            ls = sst.setdefault("late_starts", {}).setdefault(NAME, {}).setdefault(a, {})
            ls.update(twin=TWIN, twin_eq=tw.get("equity_marked", tw.get("eq")),
                      twin_trades=(tw.get("stats") or {}).get("n"), twin_open=bool(tw.get("pos")))
    return closed


def view_extra(st):
    """What the page view of one market's book adds to shadows.asset_view."""
    m = (st or {}).get("mind") or {}
    return {"label": LABEL, "nocap_lead_pts": m.get("lead_pts"), "as_of_utc": (st or {}).get("as_of_utc")}
