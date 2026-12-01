# -*- coding: utf-8 -*-
"""year_range -- H125: the year-range card and its two paper minds. PAPER ONLY. NOT passed.

Owner, 1 Dec 2026 (relayed by the AI Trading session, confirmed in this project): near the year's LOW the engine should
score longs higher and re-short less. Registered in research/HYPOTHESES.md H125 before this file existed; nothing is tuned here.

The card (`votes`): closed bars only. +1 within 10% of the lowest low of the last 365 days (the bar's own included), else 0, and 0 with
under 365 days of bars. LOW SIDE ONLY (owner, 1 Dec 2026, after the AI Trading session's replay: near the year's high the two-sided
card blocked good longs; H125's amendment).
It enters two paper minds as a H122 card does (cards6.mind_odds: share 0.10, so a full vote moves the Lead 2.0 points):
    m_year         the Setups rule on all eight markets        yardstick b_targets
    m_year_trail   the trail Setups rule on BTC and ETH        yardstick b_trail_setups
Both are shadows.MINDS entries (advanced after every other book, inside a try/except, writing only their own state). The live engine,
the Setups page, the signals and the vault never read this module. M1 (6R behind the yardstick) stops a mind.
"""
import time

import numpy as np
import pandas as pd

from . import cards6

NEAR, YEAR_MS, BAR_MS = 0.10, 365 * 86400 * 1000, cards6.BAR_MS
LABEL, HYPOTHESIS = "NOT passed, paper only", "H125"
CARD = "yr"
BACK_MS = YEAR_MS + 3 * 86400 * 1000                             # history read before the first row: the year plus slack


def votes(times, low, close, r0, n):
    """-> (votes for rows r0 .. n-1, the count near the low). `times`: the group's bar open times (ms or index)."""
    ms = np.asarray(times, dtype=np.int64) if not isinstance(times, pd.DatetimeIndex) else np.asarray(times.as_unit("ms").asi8, dtype=np.int64)
    out = np.zeros(n - r0)
    s0 = int(np.searchsorted(ms, ms[r0] - BACK_MS)) if n > r0 else r0
    idx = pd.to_datetime(ms[s0:n], unit="ms")
    lo = pd.Series(np.asarray(low[s0:n], float), index=idx).rolling("365D").min().values
    c = np.asarray(close[s0:n], float)
    full = ms[s0:n] - ms[0] >= YEAR_MS - BAR_MS                   # a year of bars exists before this row
    with np.errstate(invalid="ignore", divide="ignore"):
        near_lo = (c - lo) / lo <= NEAR
    v = np.where(full & near_lo & np.isfinite(lo), 1.0, 0.0)
    out[:] = v[r0 - s0:]
    return out, int((out == 1.0).sum())


def _start(books, a, tms, lo):
    last = ((books.get(a) or {}).get("mind") or {}).get("last_ms")
    return int(lo) if last is None else int(np.searchsorted(tms, int(last), side="right"))


class YearBook(object):
    """One H125 paper mind: `assets` it runs on, `rule` of shadows.run, its yardstick."""

    def __init__(self, name, assets, rule, yard, title):
        self.NAME, self.assets, self.rule, self.yard = name, tuple(assets), dict(rule), yard
        self.TITLE, self.LABEL, self.HYPOTHESIS = title, LABEL, HYPOTHESIS

    def advance(self, prep, group, assets, lo, n, sst, cfg=None, mains_before=None, log=None):
        from . import data, shadows
        from .config import CFG
        mine = [a for a in assets if a in self.assets]
        if not mine:
            return {}
        say = log or (lambda *_: None)
        t0 = time.perf_counter()
        st6 = sst.setdefault("year_range", {"stopped": {}})
        if st6["stopped"].get(self.NAME):
            return {}                                             # M1: stopped; the book stays as it stood
        times, tms = prep["times"], data.to_ms(prep["times"])
        books = sst.setdefault("books", {}).setdefault(self.NAME, {})
        start = dict((a, _start(books, a, tms, lo)) for a in mine)
        todo = [a for a in mine if start[a] < n]
        if not todo:
            return {}
        closed, said = {}, []
        for a in todo:
            try:
                acfg = shadows.asset_cfg(a, dict(cfg or prep["cfg"]))
                px = prep["px"][a]
                r0 = start[a]
                v, nl = votes(tms, px["low"], px["close"], r0, n)
                old = books.get(a)
                if old is None:                                   # its first live bar
                    yb = ((sst.get("books") or {}).get(self.yard) or {}).get(a) or {}
                    sst.setdefault("late_starts", {}).setdefault(self.NAME, {})[a] = {
                        "ms": int(tms[r0]), "utc": str(times[r0] + pd.Timedelta(milliseconds=CFG["bar_ms"]))[:16],
                        "main_eq": float(yb.get("equity_marked", yb.get("eq", 10000.0))), "yard": self.yard,
                        "yard_r_sum": float(((yb.get("stats") or {}).get("r_sum")) or 0.0)}
                inp = shadows.book_inputs(prep, a)
                full = np.full((len(inp["px"]["close"]), 3), np.nan)
                full[r0:n] = cards6.mind_odds(np.asarray(inp["odds"][r0:n]), {CARD: v})
                aux = shadows.aux_from_ev(prep["ev"][a], inp["px"])
                tgt = aux["targets"]
                b = shadows.run(inp["px"], full, inp["shock"], inp["tide"], inp["unit"], acfg, r0, n, state=old,
                                bias=inp["bias"], guard=inp["guard"], rule=dict(self.rule), aux=aux, times_ms=tms,
                                row_of=lambda k, tgt=tgt: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float))
                st = b["state"]
                sp = ((old or {}).get("mind") or {}).get("spoke") or [0, 0]
                st["mind"] = {"last_ms": int(tms[n - 1]), "card_now": float(v[-1]),
                              "spoke": [sp[0] + nl, sp[1] + len(v)]}                 # bars near the low, bars read
                books[a] = st
                if old is None:                                   # M1 counts from the end of the book's first step (both books)
                    sst["late_starts"][self.NAME][a]["own_r_sum"] = float(((st.get("stats") or {}).get("r_sum")) or 0.0)
                if len(b["trades"]):
                    closed[(self.NAME, a)] = b["trades"]
                said.append("%s %s" % (a, {1: "LONG", -1: "SHORT"}.get(st.get("pos", 0), "FLAT")))
            except Exception as e:
                say("%s: %s failed on %s: %r" % (group, self.NAME, a, e))
        self._kill(sst)
        say("%s: %s (%s, paper) %.3fs: %s" % (group, self.NAME, HYPOTHESIS, time.perf_counter() - t0, ", ".join(said)))
        return closed

    def _kill(self, sst):
        late = ((sst.get("late_starts") or {}).get(self.NAME)) or {}
        mine, yard = (sst.get("books") or {}).get(self.NAME) or {}, (sst.get("books") or {}).get(self.yard) or {}
        d = 0.0
        for a, ls in late.items():
            if "own_r_sum" not in ls:                             # its first step is still running: nothing to compare yet
                continue
            m, y = mine.get(a) or {}, yard.get(a) or {}
            d += (float((m.get("stats") or {}).get("r_sum") or 0.0) - float(ls["own_r_sum"])) - (
                float((y.get("stats") or {}).get("r_sum") or 0.0) - float(ls.get("yard_r_sum") or 0.0))
        if d <= -cards6.M1_R:
            sst["year_range"]["stopped"][self.NAME] = "M1: behind %s by %.1fR" % (self.yard, -d)

    def view_extra(self, st):
        m = (st or {}).get("mind") or {}
        out = {"label": LABEL}
        if m:
            out.update(card_now=m.get("card_now"), spoke=m.get("spoke"))
        return out


ALL8 = ("BTCUSDT", "ETHUSDT", "XAUUSD", "XAGUSD", "USDJPY", "SPX", "WTI", "BRENT")
BOOKS = [YearBook("m_year", ALL8, {"targets": True, "early": True}, "b_targets",
                  "Year-range card mind (H125): the Setups rule with a vote for longs near the year's low (low side only). NOT passed, paper only"),
         YearBook("m_year_trail", ("BTCUSDT", "ETHUSDT"), {"trail": True, "early": True}, "b_trail_setups",
                  "Year-range card mind on the trail rule, BTC and ETH (H125). NOT passed, paper only")]
