# -*- coding: utf-8 -*-
"""twin_main -- H154 and H155: fresh copies of the MAIN book that differ in one setting. PAPER ONLY. NOT passed.

Why (research/HYPOTHESES.md H154, H155; 9 Dec 2026). H138's fast trend (gold, silver; v5.2.15) and H141's monthly band
(BTC, ETH; v5.2.16) went live in the main books, so no untouched book is left to compare the live books with. These
books are the comparison, forward on paper, with the verdict written first. The owner, 9 Dec 2026: "Yes build it".

    t_main_live    XAUUSD, XAGUSD, BTCUSDT, ETHUSDT. The main book as the live engine runs it: `backtest.run_book`
                   called as engine15/live.py (step_group) calls it, on `live.asset_cfg` unchanged. The "with the
                   change" side (ON) of both pairs.
    t_main_no_ft   XAUUSD, XAGUSD. The same with `fast_trend` False in the copy's asset settings, so `ftrend` is not
                   passed; `trail_wait_max` 96 stays. The v5.2.14 rule: H138 undone (H154's OFF).
    t_main_no_ms   BTCUSDT, ETHUSDT. The same with `monthly_support` False, so `msupport` is not passed;
                   `size_by_stop` stays. H141 F3 undone (H155's OFF).

Each book is $10,000 a market and starts FLAT at its first live bar; nothing before counts. The live main books were
not flat then, so they are printed beside a pair and never graded against it.

How a step runs. Exactly as the live main book: one `run_book` call over the new sessions only (usually one), resumed
from the book's own record, so the cost of a step does not grow with history. The total-risk cap is the live function
(`live.risk_budget`) read on the twin's OWN books (a market the twin does not run counts as a flat $10,000 book, as an
unknown book does live). Nothing of live.py, backtest.py or shadows.run is changed.

What a book record holds (sst["books"][NAME][market], this module's only writes beside sst["late_starts"][NAME] and
sst["twin_main"][NAME]): run_book's own state; `stop`, `opened_utc`, `as_of_utc`; the page view's fields (mark,
equity_marked, stats, t_in_ms); and under "twin" what the registered reads need and no file holds: the entry stop and
size of the open trade (for R), counts of sessions, flat sessions and the decisions a rule held back
("near_monthly_support", "against_fast_trend_*", ...), and each UTC day's last position and marked equity (the "days
apart" count). sst["twin_main"][NAME][group] keeps the worst fall of the group's summed marked equity (H154's guard).
Closed trades go to out/live/shadow_trades_<book>_<MARKET>.csv in the shadow books' columns (shadows.TRADE_COLS).

They never reach the page's Setups, the signals or the vault (setups.BOOK / signals.BOOK / setups_voice name other
books; tests/test_twin_main.py). shadows.advance calls each book's `advance` after every other book, inside a
try/except; a market that fails is logged in one line and caught up at the next step. "Ahead of its twin" would not be
a proven edge: history is not proof and a pair is one sample.
"""
import time

import numpy as np
import pandas as pd

LABEL = "NOT passed, paper only"
META = "twin"                            # this module's own key in a book record (run_book never reads it)
MEM = "twin_main"                        # this module's own top-level key in the shadow state
START_EQUITY = 10000.0
DAYS_KEPT = 400                          # UTC days of (last position, marked equity) kept per market
PART_TAGS = ("T1", "T1_LATE")            # run_book's rows for a half closed at Target 1 (not a whole trade)
WATCHED = ("near_monthly_support", "against_fast_trend", "fast_trend_", "wait_for_signal_after_trail")
NEEDS = ("times", "px", "ev", "odds", "cfg")


def _utc(ms):
    return None if ms is None else str(pd.Timestamp(int(ms), unit="ms", tz="UTC"))[:16]


def _blank():
    return {"last_ms": None, "sessions": 0, "flat": 0, "reasons": {}, "reason_days": {}, "days": {}, "entry_pnl": 0.0,
            "t_in_ms": None, "stop0": None, "qty0": None}


class TwinBook(object):
    """One paper copy of the main book. differs: {} for the live rule, or the ONE asset setting that is changed."""

    def __init__(self, name, assets, differs, hypothesis, title):
        self.NAME, self.ASSETS, self.DIFFERS, self.HYPOTHESIS = name, tuple(assets), dict(differs), hypothesis
        self.TITLE, self.LABEL = title, LABEL

    # ------------------------------------------------------------------ the settings
    def settings(self, a, cfg):
        """live.asset_cfg for this market, with the book's one difference (nothing else is touched)."""
        from . import live
        return dict(live.asset_cfg(a, cfg), **self.DIFFERS)

    def book_call(self, prep, a, cfg, start, n, old, books, log=None):
        """The main book's own call, as live.step_group makes it (the section "3. decide"): the same inputs, the same
        optional arrays under the same conditions. -> (run_book's result, the asset settings)"""
        from . import backtest, live
        ev, px, times = prep["ev"][a], prep["px"][a], prep["times"]
        say = log or (lambda *_: None)
        acfg = self.settings(a, cfg)
        acfg["risk_budget_usd"] = live.risk_budget(a, {"books": books})     # the cap, on the twin's own books
        old = old or {}
        t1_of = t2_of = None
        if acfg.get("be_t1"):
            old = live.adopt_be_t1(old, px, times, start, half=bool(acfg.get("half_t1")), t2=bool(acfg.get("t2_exit")))
            if acfg.get("t2_exit"):
                t2_of = lambda i, side, entry, stop, ev=ev: live.plan_targets(       # noqa: E731
                    int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_2")
            t1_of = lambda i, side, entry, stop, ev=ev: live.plan_targets(           # noqa: E731
                int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_1")
        trail_aux = None
        if acfg.get("trail_stop"):
            from . import shadows
            ax = shadows.aux_from_ev(ev, px)
            trail_aux = {"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]}
        b = backtest.run_book(px, prep["odds"][a], ev["shock"].values, ev["tide"].values,
                              (cfg["barrier_atr"] * ev["atr1h"]).values, acfg, start, n, state=old or None,
                              bias=ev["htf_bias"].values, guard=ev["release_soon"].values, t1_of=t1_of, t2_of=t2_of,
                              trail_aux=trail_aux,
                              ftrend=backtest.fast_trend_of(ev, n) if acfg.get("fast_trend") else None,
                              msupport=live._monthly_support(a, times, px["close"], say) if acfg.get("monthly_support")
                              else None)
        return b, acfg

    # ------------------------------------------------------------------ the forward book
    def advance(self, prep, group, assets, lo, n, sst, cfg=None, mains_before=None, log=None):
        """Advance the book on its markets of this group to session n-1. A market seen for the first time starts
        FLAT at session lo; afterwards it resumes after the last session it processed.
        -> {(NAME, asset): closed trades in shadows.TRADE_COLS}"""
        from . import data, shadows                                  # shadows imports this module: late import
        from .config import CFG
        mine = [a for a in assets if a in self.ASSETS]
        if not mine or any(k not in prep for k in NEEDS):
            return {}
        say = log or (lambda *_: None)
        t0 = time.perf_counter()
        times = prep["times"]
        tms = data.to_ms(times)
        cfg = dict(cfg or prep["cfg"])
        books = dict((sst.get("books") or {}).get(self.NAME) or {})
        closed, said, ran = {}, [], {}
        for a in mine:
            try:
                old = books.get(a)
                meta = dict(_blank(), **((old or {}).get(META) or {}))
                start = int(lo) if meta["last_ms"] is None else int(np.searchsorted(tms, int(meta["last_ms"]), side="right"))
                if start >= n:
                    continue
                b, acfg = self.book_call(prep, a, cfg, start, n, old, books, log=say)
                st = dict(b["state"])
                unit = (cfg["barrier_atr"] * prep["ev"][a]["atr1h"]).values
                rows, meta, stats = self._rows(b["trades"], old, meta, tms, start, unit, acfg)
                c = prep["px"][a]["close"]
                st.update(stats=stats, mark=float(c[n - 1]), mark_ms=int(tms[n - 1]),
                          equity_marked=float(b["equity"][n - 1]), t_in_ms=meta["t_in_ms"] if st["pos"] else None,
                          qty0=float(meta["qty0"] or 0.0) if st["pos"] else 0.0,
                          opened_utc=_utc(meta["t_in_ms"]) if st["pos"] else None,
                          as_of_utc=_utc(int(tms[n - 1]) + CFG["bar_ms"]))
                self._count(meta, b, tms, start, n)
                meta["last_ms"] = int(tms[n - 1])
                st[META] = meta
                if old is None:                                      # its first live bar: the same-days references
                    mb = (mains_before or {}).get(a) or {}
                    sst.setdefault("late_starts", {}).setdefault(self.NAME, {})[a] = {
                        "ms": int(tms[start]), "utc": _utc(int(tms[start]) + CFG["bar_ms"]),
                        "main_eq": float(mb.get("equity_marked", mb.get("eq", START_EQUITY)))}
                books[a] = st
                sst.setdefault("books", {}).setdefault(self.NAME, {})[a] = st
                ran[a] = (start, b["equity"])
                if len(rows):
                    closed[(self.NAME, a)] = pd.DataFrame(rows, columns=shadows.TRADE_COLS)
                said.append("%s %s" % (a, {1: "LONG", -1: "SHORT"}.get(st["pos"], "FLAT")))
            except Exception as e:
                say("%s: %s failed on %s: %r" % (group, self.NAME, a, e))
        try:
            self._fall(sst, group, mine, ran, n)
        except Exception as e:
            say("%s: %s: the group's worst fall was not updated: %r" % (group, self.NAME, e))
        if said:
            say("%s: %s (%s, paper) %.3fs: %s" % (group, self.NAME, self.HYPOTHESIS, time.perf_counter() - t0,
                                                 ", ".join(said)))
        return closed

    def _rows(self, tr, old, meta, tms, start, unit, acfg):
        """run_book's closed rows as shadow-book rows (every row keeps run_book's own numbers; the entry time, the
        entry stop, the risk and R are added), and the record of the trade still open. A trade opened before this
        call takes its entry time, stop and size from the book's record.
        -> (rows, meta, stats)"""
        from .shadows import _blank_stats
        meta = dict(meta)
        stats = dict((old or {}).get("stats") or _blank_stats())
        qty_of = {}
        for t in tr.itertuples(index=False):                         # a trade's size at entry: its rows together
            qty_of[int(t.i_in)] = qty_of.get(int(t.i_in), 0.0) + float(t.qty)
        rows = []
        for t in tr.itertuples(index=False):
            i_in, side, p_in = int(t.i_in), int(t.side), float(t.p_in)
            if i_in >= start:                                        # opened in this call, at bar i_in's open
                t_in_ms = int(tms[i_in])
                s0 = p_in - side * acfg["stop_units"] * float(unit[i_in - 1])
                q0 = qty_of[i_in]
                fresh = meta["t_in_ms"] != t_in_ms
            else:
                t_in_ms, s0, q0, fresh = meta["t_in_ms"], meta["stop0"], meta["qty0"], False
            if fresh:
                meta["entry_pnl"] = 0.0
            meta.update(t_in_ms=t_in_ms, stop0=None if s0 is None or s0 != s0 else float(s0),
                        qty0=None if q0 is None else float(q0))
            if t.why_out == "OPEN":
                continue
            pnl = float(t.pnl_usd)
            risk = q0 * abs(p_in - s0) if (q0 and s0 is not None and s0 == s0) else np.nan
            r = pnl / risk if risk and risk == risk else np.nan
            rows.append((t_in_ms, int(tms[int(t.i_out)]), i_in, int(t.i_out), side, p_in, float(t.p_out), t.why_in,
                         t.why_out, float(t.pnl_pct), float(t.equity), float(t.qty), pnl, float(t.fees_usd),
                         np.nan if s0 is None else float(s0), risk, r, None, None))
            meta["entry_pnl"] = float(meta.get("entry_pnl") or 0.0) + pnl
            stats["pnl"] += pnl
            if r == r:
                stats["r_sum"] += r
            if t.why_out not in PART_TAGS:                           # the trade is over: counted once, parts included
                tot = meta["entry_pnl"]
                stats["n"] += 1
                stats["wins"] += int(tot > 0)
                stats["win_usd" if tot > 0 else "loss_usd"] += tot if tot > 0 else -tot
                if r == r:
                    stats["r_n"] += 1
                meta.update(entry_pnl=0.0, t_in_ms=None, stop0=None, qty0=None)
        return rows, meta, stats

    def _count(self, meta, b, tms, start, n):
        """What the reads count and no file holds: sessions, flat sessions, held-back decisions, each day's end."""
        held, eq, reason = b["held"][start:n], b["equity"][start:n], b["reason"][start:n]
        meta["sessions"] = int(meta["sessions"]) + int(n - start)
        meta["flat"] = int(meta["flat"]) + int((held == 0).sum())
        seen = dict(meta.get("reasons") or {})
        by_day = dict((w, dict(v)) for w, v in (meta.get("reason_days") or {}).items())   # since v5.2.22 (H155 needs the day)
        for k, w in enumerate(reason):
            if isinstance(w, str) and w.startswith(WATCHED):
                seen[w] = int(seen.get(w, 0)) + 1
                day, v = str(pd.Timestamp(int(tms[start + k]), unit="ms", tz="UTC"))[:10], by_day.setdefault(w, {})
                v[day] = int(v.get(day, 0)) + 1
        for v in by_day.values():
            for d in sorted(v)[:-DAYS_KEPT]:
                del v[d]
        meta["reasons"], meta["reason_days"] = seen, by_day
        days = dict(meta.get("days") or {})
        for k in range(start, n):                                    # the day's last session wins
            days[str(pd.Timestamp(int(tms[k]), unit="ms", tz="UTC"))[:10]] = [int(held[k - start]),
                                                                              round(float(eq[k - start]), 2)]
        for d in sorted(days)[:-DAYS_KEPT]:
            del days[d]
        meta["days"] = days

    def _fall(self, sst, group, mine, ran, n):
        """The worst fall of the group's summed marked equity, session by session (H154's guard). Only over sessions
        every market of the group was advanced through together; anything else is counted as a gap, not guessed."""
        if not ran:
            return
        mem = sst.setdefault(MEM, {}).setdefault(self.NAME, {}).setdefault(
            group, {"peak": None, "worst_fall_pct": 0.0, "sessions": 0, "gaps": 0})
        starts = set(s for s, _e in ran.values())
        if set(ran) != set(mine) or len(starts) != 1:
            mem["gaps"] = int(mem["gaps"]) + 1
            return
        s = starts.pop()
        tot = np.sum([np.asarray(e[s:n], dtype=float) for _s, e in ran.values()], axis=0)
        if not np.isfinite(tot).all():
            mem["gaps"] = int(mem["gaps"]) + 1
            return
        peak, worst = mem["peak"], float(mem["worst_fall_pct"])
        for v in tot:
            peak = float(v) if peak is None or v > peak else peak
            worst = min(worst, (float(v) / peak - 1.0) * 100.0)
        mem.update(peak=peak, worst_fall_pct=worst, sessions=int(mem["sessions"]) + len(tot), markets=sorted(ran))

    def view_extra(self, st):
        """What the page view of one market's book adds to shadows.asset_view."""
        st = st or {}
        return {"label": LABEL, "as_of_utc": st.get("as_of_utc")}


ON = "t_main_live"
BOOKS = [
    TwinBook(ON, ("XAUUSD", "XAGUSD", "BTCUSDT", "ETHUSDT"), {}, "H154, H155",
             "Main-book twin on the live rule (H154, H155): a fresh copy of the main book from flat. "
             "NOT passed, paper only"),
    TwinBook("t_main_no_ft", ("XAUUSD", "XAGUSD"), {"fast_trend": False}, "H154",
             "Main-book twin without the fast trend (H154): the gold and silver main book as it ran before that rule. "
             "NOT passed, paper only"),
    TwinBook("t_main_no_ms", ("BTCUSDT", "ETHUSDT"), {"monthly_support": False}, "H155",
             "Main-book twin without the monthly band (H155): the BTC and ETH main book with shorts allowed near a "
             "monthly average. NOT passed, paper only"),
]
NAMES = tuple(b.NAME for b in BOOKS)
