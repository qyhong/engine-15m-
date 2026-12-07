# -*- coding: utf-8 -*-
"""live -- the engine, awake: one step per closed 15-minute session. PAPER ONLY.

    py -3 -m engine15 step        one step now, then exit
    py -3 -m engine15 live        step a little after every 15-minute close, until stopped

One step, in order:
  1. SOURCES   fetch every bar closed since the last step; funding; then the live-only reads
               for the session that just closed (order book, open interest, Kronos, news)
               and keep them forever (data/live_<asset>.csv, data/raw/).
  2. THINK     rebuild the evidence, refit the voices week by week over the last LEARN_DAYS
               (each fit learns from all graded history) with the same code the replay uses,
               re-weigh trust on every graded call, and form the odds.
  3. DECIDE    advance each coin's paper book across the sessions not yet processed
               (the mandate in policy.py), from the state the last step left.
  4. JOURNAL   one entry per coin per session into journal/<day>.jsonl and .md.
  5. PUBLISH   out/live/page.json for the web tab (export.py).
Steps 1 to 5 run once per market group, one group after another. With ENGINE15_PARALLEL=N (N >= 2;
parallel.py) up to N groups fetch and think at the same time, each in a process of its own, and decide,
journal and publish one at a time in the same fixed order: the same files, sooner.
Nothing here places an order anywhere. It reads public market data and writes local files.
"""
import json
import os
import time

import numpy as np
import pandas as pd

from . import backtest, data, econ, export, journal, livefeeds, owner
from .config import CFG, DATA_DIR, OUT_DIR, voting_for

LEARN_DAYS = 240            # odds and trust are rebuilt over this much recent history each step
STATE = os.path.join(DATA_DIR, "live_state.json")
LIVE_OUT = os.path.join(OUT_DIR, "live")


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    return {"started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "last_session_ms": None,
            "books": {}, "version": CFG["version"]}


def save_state(state):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=1)
    os.replace(tmp, STATE)


def open_trade(asset, st, mark, close_time, cfg):
    """The execution details of one coin's book after this session: the running trade, or the
    flat book and what it is waiting for. Dollars are paper dollars."""
    fee, pend = cfg["cost_side"], st.get("pending")
    base = {"equity_realized": round(st["eq"], 2), "realized_usd": round(st["eq"] - backtest.START_EQUITY, 2),
            "fees_paid_usd": round(st.get("fees", 0.0), 2),
            "next_open": None if not pend else "%s -> %s" % (pend[0], {1: "LONG", -1: "SHORT", 0: "FLAT"}[int(pend[1])])}
    if st["pos"] == 0:
        flat = dict(base, status="FLAT", idle_sessions=st["idle"], idle_max=cfg["idle_max"], equity_marked=round(st["eq"], 2))
        if st.get("wait_signal"):                                # v5.2.8: flat after a trailing-stop exit
            wm = cfg.get("trail_wait_max")
            flat.update(wait_signal=True, waiting_for="a signal: after a trailing-stop exit there is no forced entry; "
                        "the book enters when one side clears the entry bar" + (
                            "" if not wm else ", or by the mandate once flat for %d sessions" % int(wm)) + (
                            "; with a clear faster trend (price vs a rising or falling 4h EMA20) it enters that way at "
                            "the next open" if cfg.get("fast_trend") else ""))
        return flat
    pos, qty, entry, stop = st["pos"], st["qty"], st["entry"], st["stop"]
    unreal = qty * pos * (mark - entry)
    opened = st.get("t_in_ms")
    return dict(base, status="LONG" if pos > 0 else "SHORT", opened_by=st.get("why_in"),
                opened_utc=None if not opened else str(pd.Timestamp(int(opened), unit="ms", tz="UTC"))[:16],
                sessions_held=None if not opened else int(round((close_time.timestamp() * 1000 - opened) / cfg["bar_ms"])),
                quantity=round(qty, 6), entry_price=round(entry, 2), notional_usd=round(qty * entry, 2),
                leverage=round(qty * entry / st["eq"], 2) if st["eq"] else None,
                leverage_cap=CFG.get("max_leverage", {}).get(asset, 1.0),
                stop_price=None if stop is None else round(stop, 2),
                stop_basis=("the entry price: Target 1 has traded (break-even rule)" if st.get("t1_hit")
                            else "the entry stop; it moves to the entry price once Target 1 trades") if st.get("be_t1")
                else _trail_basis(st),
                **_half_fields(st), **_trail_fields(st, pos, qty, entry, stop),
                stop_distance_pct=None if stop is None else round(abs(stop - entry) / entry * 100, 2),
                # what a stop-out would lose: 0 once the stop sits at or beyond the entry (break-even, the trail)
                risk_to_stop_usd=None if stop is None else round(qty * max(0.0, pos * (entry - stop)), 2),
                mark_price=round(mark, 2), unrealized_usd=round(unreal, 2), unrealized_pct=round(pos * (mark - entry) / entry * 100, 3),
                # R of the targets is counted on the ENTRY stop: a trailed stop is not the trade's risk
                **_target_fields(st, pos, qty, entry, st["stop0"] if (st.get("trail_stop") and st.get("stop0") is not None)
                                 else stop),
                entry_fee_usd=round(fee * qty * entry, 2), exit_fee_est_usd=round(fee * qty * mark, 2),
                net_if_closed_now_usd=round(unreal - fee * qty * (entry + mark), 2), equity_marked=round(st["eq"] + unreal, 2))


def _trail_basis(st):
    """Where the stop of a book under the trailing-stop rule sits, in words (v5.2.8); None for every other book."""
    if not st.get("trail_stop"):
        return None
    return ("trailing: the tighter of the last confirmed 15-minute swing and 2 x ATR(15m) behind the close; it never loosens"
            if st.get("trail_on") else "the entry stop; it starts trailing once the trade is 1R in profit")


def _trail_fields(st, pos, qty, entry, stop):
    """The trailing stop of a main book (v5.2.8, markets in CFG["trail_stop"]); {} for every other book."""
    if not st.get("trail_stop"):
        return {}
    locks = None if (stop is None or not st.get("trail_on")) else round(qty * pos * (stop - entry), 2)
    return {"targets_traded": "no: the trade leaves at its trailing stop or on a flip",
            "trail_on": bool(st.get("trail_on")), "stop_locks_usd": locks,
            "after_trail_exit": "flat until one side clears the entry bar (no forced entry)" if st.get("trail_wait")
            else "the 4-session mandate"}


def _half_fields(st):
    """The half closed at Target 1 (v5.2.6, markets in CFG["half_t1"]); {} for every other book."""
    if not st.get("half_t1"):
        return {}
    # v5.2.7: what the book does at its targets, in words (the page shows targets for every market; only some trade them)
    rest = {"targets_traded": "half at Target 1, the rest at Target 2" if st.get("t2_exit")
            else "half at Target 1; the rest runs with its stop at the entry"}
    part = st.get("part")
    if not part:
        return dict(rest, t1_half="due at the next open (Target 1 traded before the rule)" if st.get("half_due")
                    else "half is closed at Target 1", t1_half_closed=False)
    return dict(rest, **{"t1_half": "half closed%s" % (" at Target 1" if part.get("tag") == "T1" else " at the open after the rule began"),
            "t1_half_closed": True, "t1_half_price": round(part["qpx"] / part["q"], 5),
            "t1_half_quantity": round(part["q"], 6), "t1_half_usd": round(part["pnl"], 2)})


def _target_fields(st, pos, qty, entry, stop):
    out = {}
    for k in ("target_1", "target_2"):
        t = st.get(k)
        if t is None:
            continue
        out[k + "_price"] = round(t, 5 if t < 100 else 3 if t < 1000 else 2)
        out[k + "_basis"] = st.get(k + "_basis")
        out[k + "_pct"] = round(pos * (t - entry) / entry * 100, 2)
        out[k + "_usd"] = round(qty * pos * (t - entry), 2)
        if stop is not None and stop != entry:
            out[k + "_r"] = round(pos * (t - entry) / abs(entry - stop), 2)
    return out


def _f(row, col):
    v = row.get(col) if hasattr(row, "get") else None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def plan_targets(side, entry, stop, row):
    """Profit targets for a trade, set once at entry from the readings at the decision close.
    Target 1: the Fibonacci 1.272 extension of the 1h (else 4h) leg when that leg runs the trade's
    way and the target is 0.5 to 4 stop-distances away; else a typical day's travel (the median
    24h reach of the "Candle size and realistic targets" card); else 1.5R.
    Target 2: that leg's 1.618 extension when Target 1 came from it; else 2R.
    PLANNED levels shown on the page and graded in post-mortems; the paper book does not yet take
    profit at them (exits are charter task B)."""
    R = abs(entry - stop) if stop is not None else None
    if not R:
        return {}
    t1 = t2 = None
    for tf in ("1h", "4h"):
        d, f1, f2 = _f(row, "fib_%s_dir" % tf), _f(row, "fib_%s_t1_px" % tf), _f(row, "fib_%s_t2_px" % tf)
        if d and int(round(d)) == side and f1 is not None and 0.5 * R <= side * (f1 - entry) <= 4.0 * R:
            t1 = (f1, "Fibonacci 1.272 of the %s leg" % tf)
            if f2 is not None and side * (f2 - f1) > 0:
                t2 = (f2, "Fibonacci 1.618 of the %s leg" % tf)
            break
    if t1 is None:
        reach = _f(row, "reach_24h_med_pct")
        if reach and reach > 0:
            t1 = (entry * (1 + side * reach / 100.0), "a typical day's travel (median 24h reach %.2f%%)" % reach)
        else:
            t1 = (entry + side * 1.5 * R, "1.5 x the stop distance")
    if t2 is None or side * (t2[0] - t1[0]) <= 0:
        t2 = (entry + side * max(2.0 * R, abs(t1[0] - entry) * 1.5), "2 x the stop distance (2R)")
    return {"target_1": float(t1[0]), "target_1_basis": t1[1], "target_2": float(t2[0]), "target_2_basis": t2[1]}


def closed_trades(asset, limit=10):
    path = os.path.join(LIVE_OUT, "trades_%s.csv" % asset)
    if not os.path.exists(path):
        return []
    d = pd.read_csv(path).tail(limit).iloc[::-1]
    return json.loads(d.to_json(orient="records"))


def universes():
    """[(market group, assets)]: markets whose bars share one clock are thought about together."""
    return [(g, tuple(a)) for g, a in CFG.get("universes", (("crypto", CFG["assets"]),))]


def asset_cfg(a, cfg):
    """The asset's own fee: gold, silver, USDJPY and the S&P 500 trade far cheaper than crypto spot.
    be_t1 (v5.2.5): whether this market's main book moves its stop to the entry after Target 1 (CFG["be_t1"]).
    half_t1 (v5.2.6): whether it also closes half there (CFG["half_t1"]; only markets that are in be_t1 too).
    t2_exit (v5.2.7): whether the rest is closed at Target 2 (CFG["t2_exit"]; only markets that are in half_t1 too).
    trail_stop (v5.2.8): whether the stop trails after 1R (CFG["trail_stop"]; never a market that is in be_t1).
    trail_wait (v5.2.8): whether a trail exit switches the forced entry off (CFG["trail_wait_signal"]).
    trail_wait_max (v5.2.14): the most flat sessions that wait lasts (CFG["trail_wait_max"]; None: no end).
    fast_trend (v5.2.15, H138): the fast-trend re-entry and no trade against it (CFG["fast_trend_reentry"]; only
    markets under the trail wait).
    size_by_stop, monthly_support (v5.2.16, H141 F1 and F3): CFG["size_by_stop"], CFG["monthly_support"]."""
    be = a in (CFG.get("be_t1") or ())
    half = be and a in (CFG.get("half_t1") or ())
    trail = (not be) and a in (CFG.get("trail_stop") or ())
    return dict(cfg, cost_side=CFG.get("asset_cost", {}).get(a, cfg["cost_side"]),
                leverage_cap=CFG.get("max_leverage", {}).get(a, 1.0),
                fill_delay_bars=CFG.get("fill_delay", {}).get(a, 0),
                early_fill=a in (CFG.get("early_entry") or ()),    # v5.2.9: the Setups book's early entry (shadows.run)
                be_t1=be, half_t1=half, t2_exit=half and a in (CFG.get("t2_exit") or ()),
                trail_stop=trail, trail_wait=trail and a in (CFG.get("trail_wait_signal") or ()),
                trail_wait_max=(CFG.get("trail_wait_max") or {}).get(a) if trail and a in (CFG.get("trail_wait_signal") or ())
                else None,                                 # v5.2.14: the wait ends after this many flat sessions
                fast_trend=trail and a in (CFG.get("trail_wait_signal") or ()) and a in (CFG.get("fast_trend_reentry") or ()),
                size_by_stop=a in (CFG.get("size_by_stop") or ()), monthly_support=a in (CFG.get("monthly_support") or ()))


def _monthly_support(a, times, close, log=print):
    """v5.2.16: monthly.near_support for the main book; on any failure None (the rule then does nothing) and a log line."""
    try:
        from . import monthly
        return monthly.near_support(a, times, close)
    except Exception as e:                                         # never stop the step over the monthly levels
        log("%s: monthly levels failed, the monthly-support rule is off this step: %r" % (a, e))
        return None


def adopt_be_t1(old, px, times, lo, half=False, t2=False):
    """A trade that was already running when its market came under the break-even rule (v5.2.5): give its state
    what backtest.run_book needs. t1 = the Target 1 planned at its entry; t1_hit = whether any bar from the entry
    bar to the last journaled one (lo - 1) traded through it; if so the stop goes to the entry now (never looser),
    live from bar lo. The past is not rewritten: bars before lo are not re-checked against the moved stop.
    half (v5.2.6, the market is in CFG["half_t1"]): a running trade whose Target 1 has already traded and that has
    no half closed yet gets half_due = True: run_book closes half at the next bar's open, at that open's price.
    t2 (v5.2.7, the market is in CFG["t2_exit"]): the running trade gets the Target 2 planned at its entry; the
    rest is closed there by run_book in the first bar from lo that trades it (never back-dated).
    -> a new state dict; `old` itself is returned when there is nothing to adopt."""
    if not old or not old.get("pos"):
        return old
    if "t1_hit" in old:
        new = old
    else:
        new = _adopt_stop(old, px, times, lo)
    if half and "half_due" not in new:
        new = dict(new, half_t1=True, half_due=bool(new.get("t1_hit")) and not new.get("part"))
    if t2 and "t2" not in new:
        new = dict(new, t2_exit=True, t2=new.get("target_2"))
    return new


def _adopt_stop(old, px, times, lo):
    from . import exits
    new = dict(old, be_t1=True, t1=old.get("target_1"), t1_hit=False, stop0=old.get("stop"))
    t1, t_in = new["t1"], old.get("t_in_ms")
    if t1 is None or t_in is None or new["stop"] is None:
        return new
    i0 = int(times.searchsorted(pd.Timestamp(int(t_in), unit="ms", tz="UTC"), side="left"))
    if i0 >= lo:
        return new
    pos = int(old["pos"])
    hi_, lo_ = np.nanmax(px["high"][i0:lo]), np.nanmin(px["low"][i0:lo])
    if exits.reached(pos, hi_, lo_, float(t1)):
        new["t1_hit"] = True
        new["stop"] = float(exits.be_stop(pos, float(old["entry"]), float(old["stop"])))
    return new


def risk_budget(asset, state):
    """USD of stop-risk the total-risk cap leaves for a new entry on `asset`: cap x total equity of all
    main books, minus what the OTHER open books would lose at their stops."""
    cap = CFG.get("risk_cap_pct")
    if not cap:
        return None
    books = state.get("books", {})
    every = [a for _, assets in universes() for a in assets]
    total = sum(float((books.get(a) or {}).get("eq", 10000.0)) for a in every)
    used = 0.0
    for a in every:
        b = books.get(a) or {}
        if a != asset and b.get("pos") and b.get("stop") is not None:
            # what a stop-out would LOSE: nothing once the stop sits at or beyond the entry (break-even, the trail)
            used += float(b["qty"]) * max(0.0, int(b["pos"]) * (float(b["entry"]) - float(b["stop"])))
    return cap / 100.0 * total - used


def _update_bars(a):
    if a in CFG.get("crypto", CFG["assets"]):
        df, _ = data.update(a)
        data.update_funding(a)
        return df
    from . import extdata
    df, n = extdata.update(a, log=lambda *_: None)
    if not n:                                                      # the usual feed served no new bar: when it has
        try:                                                       # fallen behind an OPEN market (a US holiday, an
            from . import bridge                                   # outage), a second source carries the moves
            got, k = bridge.fill(a, log=lambda t: print(t, flush=True))        # (bridge.py; paper markets only)
            if k:
                df = got
        except Exception:
            pass
    return df


class StepClock:
    """Where a step's time went, for the log (time.perf_counter; nothing else reads it). lap(name)
    books the time since the last lap under `name`. A clock must never stop a step: every method
    keeps its own errors to itself."""

    def __init__(self):
        self.parts, self.notes = {}, {}                            # name -> seconds (first-seen order), name -> remark
        try:
            self.t0 = self.last = time.perf_counter()
        except Exception:
            self.t0 = self.last = None

    def lap(self, name, note=None):
        try:
            now = time.perf_counter()
            self.parts[name] = self.parts.get(name, 0.0) + (now - self.last)
            self.last = now
            if note:
                self.notes[name] = str(note)
        except Exception:
            pass

    def lap_parts(self, parts, rest, notes=None):
        """The time since the last lap, split as `parts` ({name: seconds}, measured by the callee);
        what they do not cover goes to `rest`."""
        try:
            now = time.perf_counter()
            left = now - self.last
            self.last = now
            for k, v in (parts or {}).items():
                self.parts[k] = self.parts.get(k, 0.0) + float(v)
                left -= float(v)
            if left > 0.05 or not parts:
                self.parts[rest] = self.parts.get(rest, 0.0) + max(left, 0.0)
            for k, v in (notes or {}).items():
                if v:
                    self.notes[k] = str(v)
        except Exception:
            pass

    def slowest(self, floor=1.0):
        """"flows 31.0, cryptox 22.1": the parts that took `floor` seconds or more, slowest first."""
        try:
            return ", ".join("%s %.1f" % (k, v) for k, v in sorted(self.parts.items(), key=lambda kv: -kv[1]) if v >= floor)
        except Exception:
            return ""

    def line(self, label):
        """"timing <label>: 12.3s = bars 1.0 | cache 8.2 (96 rows) | ..." (parts under 0.05 s are left out)."""
        try:
            total = time.perf_counter() - self.t0
            bits = []
            for k, v in self.parts.items():
                if v >= 0.05 or k in self.notes:
                    bits.append("%s %.1f%s" % (k, v, " (%s)" % self.notes[k] if k in self.notes else ""))
            other = total - sum(self.parts.values())
            if other >= 0.5:
                bits.append("other %.1f" % other)
            return "timing %s: %.1fs = %s" % (label, total, " | ".join(bits) or "-")
        except Exception as e:
            return "timing %s: not available (%r)" % (label, e)

    def say(self, log, label):
        try:
            log(self.line(label))
        except Exception:
            pass


def _think_notes(prep, key=None):
    """Remarks for the timing line of a lean think: what the evidence store and the refits did
    (key="timing": the seconds leanprep measured instead). Never raises."""
    try:
        if key:
            return dict(prep.get(key) or {})
        rep, fits = prep.get("evcache") or {}, prep.get("fits") or {}
        cache = "rebuilt" if rep.get("rebuilt") else "%d rows" % rep.get("rows_written", 0)
        if rep.get("checked"):
            cache += ", daily check"
        if rep.get("evidence_s") is not None and not rep.get("rebuilt"):
            cache += ", readings %.1f" % rep["evidence_s"]
        return {"cache": cache, "voices": "%d refits" % fits["refits"] if fits.get("refits") else None}
    except Exception:
        return {}


# ------------------------------------------------------------------ the daily check's report (telegram_notify reads it)
# Owner, 19 Nov 2026: "add an alert" when the reading cache's daily check (evcache.update) finds many old rows changed.
# The lean think's report is turned into one small entry per group right after the think (check_entry) and written
# in the guarded part of the group's step (write_check_report): one group at a time, in the groups' fixed order, in
# the step one after another and in the parallel step's worker alike (it holds the turn there). Never raises.
CHECK_REPORT = os.path.join(DATA_DIR, "check_report.json")


def check_entry(prep, now_s=None):
    """The lean think's evcache report -> this group's entry of data/check_report.json, or None when no daily check
    ran (no lean think, a rebuild, or not the first step of the UTC day)."""
    try:
        rep = (prep or {}).get("evcache")
        if not isinstance(rep, dict) or not (rep.get("checked") or rep.get("check_stopped")):
            return None
        now_s = time.time() if now_s is None else now_s
        stop = rep.get("check_stopped")
        return {"day": time.strftime("%Y-%m-%d", time.gmtime(now_s)),
                "changed_rows": dict((str(a), int(n)) for a, n in (rep.get("changed_rows") or {}).items()),
                "stopped": bool(stop), "stop_reason": str(stop)[:200] if stop else None,
                "seconds": round(float(rep.get("seconds") or 0.0), 1),
                "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_s))}
    except Exception:
        return None


def write_check_report(g, entry, log=print, path=None):
    """This group's entry into data/check_report.json ({"groups": {group: entry}}), written atomically. Called only
    where the group holds the turn, so the groups never write it at the same time. -> True when written."""
    if entry is None:
        return False
    path = path or CHECK_REPORT
    try:
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except Exception:                                          # missing or garbled: start a new one
            doc = {}
        if not isinstance(doc, dict) or not isinstance(doc.get("groups"), dict):
            doc = {"groups": {}}
        doc["groups"][g] = entry
        doc["updated_utc"] = entry.get("at_utc")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, sort_keys=True)
        os.replace(tmp, path)
        return True
    except Exception as e:
        try:
            log("%s: the daily check report could not be written (%r)" % (g, e))
        except Exception:
            pass
        return False


def step(log=print, fetch=True):
    """One step for every market group; a group whose market has no new closed bar (the S&P at
    night, everything but crypto at the weekend) is skipped. One page for all of them."""
    t0 = time.time()
    tm = StepClock()                                               # where the time went: one "timing" line per group
    if fetch:                                                      # that stepped and one for the whole step
        from .evidence import SOURCES
        src = StepClock()                                          # each source module's own seconds
        for m in SOURCES:                                          # cards 11 to 20 keep their own files fresh
            try:
                m.update(log=lambda *_: None)
            except Exception as err:
                log("source %s did not update: %r" % (m.__name__, err))
            src.lap(str(getattr(m, "__name__", m)).rsplit(".", 1)[-1])
        tm.lap("sources", src.slowest())
        econ.update_calendar()
        if time.gmtime().tm_min < 15:                              # the macro tape is daily: once an hour is plenty
            econ.update_macro()
        tm.lap("calendar")
    try:                                                           # answers given on the web page (PIN checked there)
        from . import inbox
        if fetch:
            inbox.pull(log=log)                                    # server -> data/answers_inbox.jsonl (pull tool)
        inbox.read_new(log=log)
    except Exception as e:
        log("web answers could not be read: %r" % (e,))
    tm.lap("answers")
    state = load_state()
    try:                                                           # charter L1/L5: the daily and weekly discovery reports
        from . import reports
        reports.daily(state, log=log)
        save_state(state)
        if state.get("ideas_day") != state.get("report_day"):      # charter L3: the idea queue, once a day
            if reports.idea_queue(log=log):
                state["ideas_day"] = state.get("report_day")
    except Exception as e:
        log("reports: %r" % (e,))
    tm.lap("reports")
    out, page = [], None
    todo, par = universes(), parallel_workers()
    if par:                                                        # ENGINE15_PARALLEL >= 2: the groups think at the same
        done = []                                                  # time (parallel.py); a group it could not step is left
        try:                                                       # for the loop below, which is the step as it always was
            from . import parallel
            page = parallel.run(todo, state, out, tm, log=log, fetch=fetch, workers=par, finished=done)
        except Exception as e:
            log("parallel step failed (%r): the market groups one after another" % (e,))
        todo = [x for x in todo if x[0] not in done]
    for g, assets in todo:
        try:
            got = step_group(g, assets, state, log=log, fetch=fetch)
        except Exception as e:                                     # one market failing never stops the others
            log("%s: STEP FAILED: %r" % (g, e))
            tm.lap(g, "FAILED")
            continue
        tm.lap(g, None if got else "no new bar")
        if got:
            out += got[0]
            page = got[1]
    try:                                                           # the strategy books run AFTER the groups fetched the new
        from . import reports                                      # bars, so a decision at a close is made on that close
        pb_rows = reports.playbooks(log=log)                       # (before 12 Nov 2026 they ran first, on bars one step old,
        reports.scoreboard(pb_rows, log=log)                       # and were recorded ~16 min late: optimistic fills)
        tm.lap("strategy books")
        if page is not None:
            from . import export
            page = export.rewrite_merged(LIVE_OUT)                 # the page carries the books as they stand now
            tm.lap("page")
    except Exception as e:
        log("strategy books: %r" % (e,))
        tm.lap("strategy books")
    if page is None:
        tm.say(log, "step")
        return out or None
    sinfo = None
    try:                                                           # setups.json beside the page (setups.py: one call per
        from . import setups                                       # market for the Setups page); it never stops the step,
        sinfo = setups.write(page, out_dir=LIVE_OUT, log=log)      # the page or the push
        log(setups.line(sinfo))
    except Exception as e:
        log("setups: not written (%r)" % (e,))
    tm.lap("setups")
    if sinfo and os.environ.get("MIND15_VAULT_CONFIG"):            # the BTC/ETH book (+ exit intents) to the VIP vault on
        try:                                                       # 127.0.0.1, from the setups.json just written (owner's
            from . import vault_feed                               # exception, 18 Nov 2026); it never stops the step
            vault_feed.run(sinfo["path"], log=log)
        except Exception as e:
            log("vault: not sent (%r)" % (e,))
        tm.lap("vault")
    try:                                                           # the trail book's dry run (docs/TRAIL_SWITCH_PLAN.md):
        from . import vault_feed                                   # what WOULD go to the vault, as a file; never posted,
        if sinfo and not vault_feed.SEND_TRAIL:                    # and never stops the step
            from . import trail_preview
            log(trail_preview.write(page, LIVE_OUT))
    except Exception as e:
        log("trail preview: not written (%r)" % (e,))
    try:                                                           # stocks.json: the S&P 500 model read on the Setups
        from . import stocks                                       # page's top five stocks (stocks.py: paper, read only,
        info = stocks.maybe_run(out, out_dir=LIVE_OUT, data_dir=os.path.dirname(STATE), log=log)   # its own files);
        if info:                                                   # never stops the step (None: no pass yet, no line)
            log(stocks.line(info))
    except Exception as e:
        log("stocks: not written (%r)" % (e,))
    tm.lap("stocks")
    try:                                                           # b_trail_book.json: the B trail shadow book's history
        from . import book_view                                    # replay and live record in one file (book_view.py:
        info = book_view.write(page, out_dir=LIVE_OUT, live_dir=LIVE_OUT, log=log)   # paper, read only); never stops
        if info:                                                   # the step, the page or the push (None: no page or no
            log(book_view.line(info))                              # B trail book on it, no line)
    except Exception as e:
        log("b_trail book: not written (%r)" % (e,))
    tm.lap("book view")
    from . import push
    if push.enabled():                                             # to the web server, only when switched on
        log("web push: %s" % push.push(page)[1])
        tm.lap("push")
    start_zh(log)                                                  # the Chinese maps, in their own process (zh_live.py)
    tm.say(log, "step")
    log("step done in %.0fs: %d entries ; page %s" % (time.time() - t0, len(out), page))
    return out


def start_zh(log=print):
    """Start engine15.zh_live as its own process and do not wait (owner, 28 Nov 2026: the site's Chinese pages fully
    translated, from a phrase book). A failure to start is one log line and stops nothing."""
    try:
        from . import zh_live
        if not zh_live.ready() or not os.environ.get(zh_live.WEB_ENV) or "PYTEST_CURRENT_TEST" in os.environ:
            return False                                           # only on the server (its served folder is set)
        import subprocess
        import sys
        subprocess.Popen([sys.executable, "-m", "engine15.zh_live"], cwd=os.path.dirname(os.path.dirname(__file__)),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except Exception as e:
        log("zh: not started (%r)" % (e,))
        return False


def parallel_workers():
    """ENGINE15_PARALLEL: how many market groups may think at the same time (parallel.py). Unset, empty,
    0, 1 or not a number -> 0: one group after another, the step as it always was."""
    try:
        n = int(os.environ.get("ENGINE15_PARALLEL", "0").strip() or 0)
    except ValueError:
        return 0
    return n if n >= 2 else 0


def _take_turn(gate, tm):
    """The parallel step only (gate is None otherwise): wait here until every earlier market group has
    finished its step, then go on with the state they left. -> (state, its marks)"""
    state = gate()
    tm.lap("wait for turn")
    return state, state.setdefault("last_ms", {})


def step_group(g, assets, state, log=print, fetch=True, gate=None):
    """One market group's step. gate: None, always, in the step as it always was. The parallel step
    (parallel.py) runs this in a process of the group's own and passes a gate: what comes before it (bars,
    live reads, the lean think) touches only this group's own files and runs beside the other groups; from
    the gate on (decide, shadow books, journal, state, page: they read and write what the groups share, and
    a full prepare, which holds all history in memory) one group runs at a time, in the groups' fixed order."""
    assets = list(assets)
    tm = StepClock()
    bars, funding, live = {}, {}, {}
    for a in assets:                                               # 1. sources
        bars[a] = _update_bars(a) if fetch else data.load(a)
    tm.lap("bars")
    if gate is not None and fetch:                                 # the parallel step only: this group fetches earlier in
        from . import parallel                                     # the step than it used to, so a bar that is due and not
        if parallel.wait_for_bars(g, assets, bars, _update_bars, log=log):     # published yet is asked for again for a while
            tm.lap("bar wait")
    last_open = min(df.index[-1] for df in bars.values())
    close_s = int(last_open.timestamp()) + CFG["bar_ms"] // 1000
    marks = state.setdefault("last_ms", {})
    done = marks.get(g, state.get("last_session_ms") if g == "crypto" else None)
    if done is not None and int(last_open.timestamp() * 1000) <= done:
        return None                                                # this market has not closed a new bar
    crypto = CFG.get("crypto", CFG["assets"])
    raws = {}
    for a in assets:
        if fetch and time.time() - close_s < 900:                  # live reads belong to the session just closed
            if a in crypto:
                reads, raws[a] = livefeeds.collect(a, close_s)
            else:                                                  # no book, open interest or crypto news there
                reads, payload = livefeeds.kronos(a, close_s)
                raws[a] = {"kronos": payload}
            if reads:
                livefeeds.upsert_live(a, {int(last_open.timestamp()) * 1000: reads})
        funding[a] = data.load_funding(a) if a in crypto else None
        live[a] = livefeeds.load_live(a)
    tm.lap("live reads")
    bars = dict((a, df[df.index <= last_open]) for a, df in bars.items())      # all history: the voices learn from all of it
    cfg = dict(CFG, assets=tuple(assets), birth=str((last_open - pd.Timedelta(days=LEARN_DAYS)).date()),
               voting=voting_for(g))                                # v5.1: the group's own voting cards
    if g in CFG.get("group_horizon", {}):
        cfg["horizon"] = CFG["group_horizon"][g]
    prep = None                                                    # 2. think
    if os.environ.get("ENGINE15_LEAN", "0") == "1":                # the evidence store and cached refits (leanprep.py), opt-in
        try:
            from . import leanprep
            prep = leanprep.prepare_live(cfg, bars, funding, live, g)
        except Exception as e:
            log("%s: lean think failed (%r): the full prepare instead" % (g, e))
            prep = None
            tm.lap("lean think (failed)")
    if prep is None:
        if gate is not None:
            (state, marks), gate = _take_turn(gate, tm), None
        prep = backtest.prepare(cfg=cfg, bars=bars, funding=funding, live=live)
        tm.lap("full prepare")
    else:
        tm.lap_parts(_think_notes(prep, "timing"), "think", _think_notes(prep))
    check = check_entry(prep)                                      # the daily check's report, if one ran (written below)
    times = prep["times"]
    n = len(times)
    lo = n - 1 if done is None else int(times.searchsorted(pd.Timestamp(done, unit="ms", tz="UTC"), side="right"))
    if "lean_lo" in prep and lo < prep["lean_lo"]:                 # a catch-up older than the birth date: all of it
        if gate is not None:
            (state, marks), gate = _take_turn(gate, tm), None
        prep = backtest.prepare(cfg=cfg, bars=bars, funding=funding, live=live)
        tm.lap("full prepare")
    if lo >= n:
        if check is not None:                                      # the check still ran: its report, in the turn
            if gate is not None:
                (state, marks), gate = _take_turn(gate, tm), None
            write_check_report(g, check, log=log)
        log("%s: nothing new: the last closed session (%s) is already in the journal" % (g, times[-1]))
        return None
    if gate is not None:
        (state, marks), gate = _take_turn(gate, tm), None
    write_check_report(g, check, log=log)                          # the guarded part: one group at a time, in order
    books, entries, trades_now = {}, [], {}
    for a in assets:                                               # 3. decide
        ev = prep["ev"][a]
        old = state["books"].get(a) or {}
        acfg = asset_cfg(a, cfg)
        acfg["risk_budget_usd"] = risk_budget(a, state)          # the total-risk cap across all main books
        t1_of = t2_of = None
        if acfg.get("be_t1"):                                    # v5.2.5: the stop to entry after Target 1 (CFG["be_t1"])
            old = adopt_be_t1(old, prep["px"][a], times, lo,     # a trade already running comes under the rule now
                              half=bool(acfg.get("half_t1")), t2=bool(acfg.get("t2_exit")))
            if acfg.get("t2_exit"):                              # v5.2.7: the rest out at the Target 2 the page shows
                t2_of = lambda i, side, entry, stop, ev=ev: plan_targets(
                    int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_2")
            t1_of = lambda i, side, entry, stop, ev=ev: plan_targets(   # the same Target 1 the page shows (below)
                int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_1")
        trail_aux = None
        if acfg.get("trail_stop"):                               # v5.2.8: the trailing stop (CFG["trail_stop"]), on the
            from . import shadows                                # very arrays the B trail shadow book reads
            ax = shadows.aux_from_ev(ev, prep["px"][a])
            trail_aux = {"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]}
        b = backtest.run_book(prep["px"][a], prep["odds"][a], ev["shock"].values, ev["tide"].values,
                              (cfg["barrier_atr"] * ev["atr1h"]).values, acfg, lo, n, state=old or None,
                              bias=ev["htf_bias"].values, guard=ev["release_soon"].values, t1_of=t1_of, t2_of=t2_of,
                              trail_aux=trail_aux,
                              ftrend=backtest.fast_trend_of(ev, n) if acfg.get("fast_trend") else None,   # v5.2.15
                              msupport=_monthly_support(a, times, prep["px"][a]["close"], log) if acfg.get("monthly_support")
                              else None)                                                 # v5.2.16
        books[a] = b
        tr = b["trades"]
        closed = tr[tr.why_out != "OPEN"]
        if len(closed):
            os.makedirs(LIVE_OUT, exist_ok=True)
            path = os.path.join(LIVE_OUT, "trades_%s.csv" % a)
            carried = "" if not old.get("t_in_ms") else str(pd.Timestamp(int(old["t_in_ms"]), unit="ms", tz="UTC"))
            rows = closed.assign(time_out=times[closed.i_out.values].astype(str),
                                 time_in=[str(times[i]) if i >= lo else carried for i in closed.i_in.values])
            rows = rows.drop(columns=["i_in", "i_out"])
            if os.path.exists(path):                               # one growing file; older rows keep their columns
                rows = pd.concat([pd.read_csv(path), rows], ignore_index=True)
            rows.to_csv(path, index=False)
        new = b["state"]
        if new["pos"] != 0:                                        # when the running trade was opened
            new["t_in_ms"] = int(times[new["i_in"]].timestamp() * 1000) if new["i_in"] >= lo else old.get("t_in_ms")
            same = old.get("pos") == new["pos"] and old.get("t_in_ms") == new["t_in_ms"] and old.get("target_1") is not None
            if same:                                               # targets are set once, at entry, and kept
                for k in ("target_1", "target_1_basis", "target_2", "target_2_basis"):
                    new[k] = old.get(k)
            else:
                k_dec = max(new["i_in"] - 1, 0) if new["i_in"] >= lo else n - 1   # the decision close (or now, for a carried trade)
                s0 = new.get("stop0") if new.get("stop0") is not None else new.get("stop")   # the stop at entry
                new.update(plan_targets(int(new["pos"]), float(new["entry"]), s0, ev.iloc[k_dec]))
        state["books"][a] = new
        trades_now[a] = open_trade(a, new, float(prep["px"][a]["close"][n - 1]), times[n - 1] + pd.Timedelta(minutes=15), acfg)
    tm.lap("decide")
    shadow_view = None                                             # 3b. the challenger shadow books (shadows.py)
    try:                                                           # same odds and readings; never stops the main step
        from . import shadows
        shadow_view = shadows.step(prep, g, assets, n, cfg=cfg, main_books=state["books"], log=log)
    except Exception as e:
        log("%s: shadow books failed: %r" % (g, e))
    tm.lap("shadow books")
    store = backtest.store_from(prep, books, (lo, n))
    for i in range(lo, n):                                         # 4. journal
        for a in assets:
            entries.append(journal.entry(store, a, i, raw=raws.get(a) if i == n - 1 else None,
                                         trade=trades_now[a] if i == n - 1 else None))
    seen = state.setdefault("version_seen", {})                    # a new version is said once in each group's journal
    if entries and seen.get(g) != CFG["version"]:
        from .config import VERSION_NOTE
        for e in entries[-len(assets):]:
            e["version_note"] = "%s (was %s)" % (VERSION_NOTE, seen.get(g) or state.get("version") or "unknown")
        seen[g] = CFG["version"]
    written = journal.save_entries(entries)
    for e in entries[-len(assets):]:                               # the question asked this session goes on the audit trail
        owner.log_question(e)
    marks[g] = int(times[-1].timestamp() * 1000)
    if g == "crypto":
        state["last_session_ms"] = marks[g]
    save_state(state)
    tm.lap("journal")
    page = export.write_page(store, state, entries, out_dir=LIVE_OUT, group=g, shadows=shadow_view)     # 5. publish
    tm.lap("page")
    for e in entries[-len(assets):]:
        log("%s %s  %s" % (e["time"], e["asset"], e["decision"]))
    log("%s: %d sessions journaled -> %s" % (g, n - lo, written[-1] if written else "-"))
    tm.say(log, g)
    return entries, page


def stay_awake(log=print):
    """Ask Windows not to idle-sleep while this loop runs (the same request a video player makes;
    it ends with the process and changes no setting). A closed lid or choosing Sleep still sleeps.
    Why: on the night of 10-11 Nov 2026 the laptop slept from 18:15 to 04:45 UTC and the engine
    missed ten hours of live reads."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ok = bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))
        log("keep-awake: %s" % ("on (Windows will not idle-sleep while the loop runs)" if ok else "refused by Windows"))
        return ok
    except Exception as e:
        log("keep-awake: not available (%r)" % (e,))
        return False


def loop(log=print, delay_s=75):
    """Step shortly after every 15-minute close. The delay lets the exchange finish the candle
    and the Kronos job publish its forecast for it."""
    stay_awake(log)
    while True:
        try:
            step(log=log)
        except Exception as e:                                      # a failed step is logged, the loop goes on
            log("STEP FAILED: %r" % (e,))
        now = time.time()
        wait = 900 - (now % 900) + delay_s
        log("sleeping %.0fs until the next close" % wait)
        until = now + wait                                          # short naps against the wall clock: when the laptop
        while time.time() < until:                                  # (a paused VM) wakes, one long sleep() resumes where
            time.sleep(max(0.5, min(30.0, until - time.time())))    # it froze (13 Nov 2026: page 50 min late); this
        if time.time() - until > 120:                               # notices within 30 s and steps at once
            log("woke %.0fs late (the laptop slept); catching up" % (time.time() - until))
