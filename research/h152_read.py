# -*- coding: utf-8 -*-
"""H152 (registered 8 Dec 2026, 14:58 UTC): the forward read. Each coin on its own helper: does ETH do better on the OLD
Lead (the paper book m_old_lead_trail) than on the centred one (m_centred_trail)? READ ONLY: it opens the shadow
books' state file, prints, and writes nothing. The spec and the pass rule are research/HYPOTHESES.md "## H152".

    py -3 research/h152_read.py <path to data/shadow_state.json> [--today YYYY-MM-DD]

On the Mind 15 box the file is the engine's data/shadow_state.json (engine15/shadows.py STATE_PATH); read a copy, or
the file itself (it is only opened for reading). What it reads there, per book and market: the book's "mind" record,
"setups" (every closed setup: its opening Lead in points in its own direction at the close that decided the entry, its
R, its entry and exit times) and "open" (the setup held now), written by engine15/centred_mind.note_setups; and
late_starts["m_old_lead_trail"], the new book's first live bar. Only setups opened at or after that bar count, in both
books. A setup with no recorded Lead or no R is never joined or summed; it is counted on a line of its own.

It prints "no verdict: N of 30" until OLD has 30 closed joined ETH longs; from 8 Jun 2027 with fewer, "too few to
read". The worst fall is h126.fall_r (summed R in exit order), the convention H151 used.
"""
import argparse
import json
import os
import sys
from datetime import date, datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

OLD, CENTRED = "m_old_lead_trail", "m_centred_trail"
ETH, BTC = "ETHUSDT", "BTCUSDT"
BAR_OLD, BAR_CENTRED, BAR_CONTROL, BAR_BTC = 3.0, 3.0, 3.73, 5.0     # as registered
NEED = 30                                                            # closed joined ETH longs on OLD before any verdict
MARGIN_R, FALL_SLACK_R = 3.0, 3.0
LAST_DAY = date(2027, 6, 8)


def fall_r(times, r):
    """h126.fall_r itself (research/h126_bounce_add.py): the worst fall of the summed R in exit order."""
    import h126_bounce_add as h126
    return h126.fall_r(times, r)


def first_bar(sst, sym):
    """The open time (ms) of the new book's first live bar on this market, or None while it has no book."""
    ls = ((sst.get("late_starts") or {}).get(OLD) or {}).get(sym) or {}
    return None if ls.get("ms") is None else int(ls["ms"])


def _mind(sst, book, sym):
    return (((sst.get("books") or {}).get(book) or {}).get(sym) or {}).get("mind") or {}


def joined_longs(sst, book, sym, bar, since_ms):
    """The book's closed LONG setups on this market opened at or after since_ms whose opening Lead is at least `bar`.
    -> {"n", "sum_r", "fall_r", "t_out", "r", "no_lead", "no_r", "open": 1 if such a setup is held now}"""
    out = {"n": 0, "sum_r": 0.0, "fall_r": 0.0, "t_out": [], "r": [], "no_lead": 0, "no_r": 0, "open": 0}
    if since_ms is None:
        return out
    m = _mind(sst, book, sym)
    for s in m.get("setups") or []:
        if s.get("side") != 1 or s.get("t_in_ms") is None or int(s["t_in_ms"]) < since_ms:
            continue
        if s.get("lead_pts") is None:
            out["no_lead"] += 1
        elif float(s["lead_pts"]) >= bar:
            if s.get("r") is None or s.get("t_out_ms") is None:
                out["no_r"] += 1
            else:
                out["t_out"].append(int(s["t_out_ms"]))
                out["r"].append(float(s["r"]))
    o = m.get("open") or {}
    if o.get("side") == 1 and o.get("t_in_ms") is not None and int(o["t_in_ms"]) >= since_ms \
            and o.get("lead_pts") is not None and float(o["lead_pts"]) >= bar:
        out["open"] = 1
    out["n"], out["sum_r"] = len(out["r"]), float(sum(out["r"]))
    out["fall_r"] = fall_r(out["t_out"], out["r"]) if out["r"] else 0.0
    return out


def _utc(ms):
    return "-" if ms is None else datetime.fromtimestamp(int(ms) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def _row(label, c):
    extra = "".join(", %d %s" % (c[k], w) for k, w in (("open", "open now (not counted)"), ("no_lead", "with no recorded Lead"),
                                                        ("no_r", "with no R")) if c[k])
    return "  %-34s %3d closed  %+8.2fR  worst fall %+7.2fR%s" % (label, c["n"], c["sum_r"], c["fall_r"], extra)


def read(sst, today=None):
    """-> (lines to print, the numbers). today: a date (default: now, UTC)."""
    today = today or datetime.now(timezone.utc).date()
    t_eth, t_btc = first_bar(sst, ETH), first_bar(sst, BTC)
    old = joined_longs(sst, OLD, ETH, BAR_OLD, t_eth)
    cen = joined_longs(sst, CENTRED, ETH, BAR_CENTRED, t_eth)
    ctl = joined_longs(sst, CENTRED, ETH, BAR_CONTROL, t_eth)
    b_old = joined_longs(sst, OLD, BTC, BAR_BTC, t_btc)
    b_cen = joined_longs(sst, CENTRED, BTC, BAR_BTC, t_btc)
    L = ["H152: ETH on the OLD Lead against the centred Lead, forward on paper (read only; %s UTC)" % today.isoformat()]
    if t_eth is None:
        L.append("%s has no ETH book yet (no first live bar in the file): nothing to count." % OLD)
    else:
        L.append("Counted: setups opened at or after %s's first live bar, %s UTC (bar open; ETH), closed, in their own R."
                 % (OLD, _utc(t_eth)))
    L.append("ETH joined longs (opening Lead at least the bar):")
    L.append(_row("OLD      %s, bar %.2f" % (OLD, BAR_OLD), old))
    L.append(_row("CENTRED  %s, bar %.2f" % (CENTRED, BAR_CENTRED), cen))
    L.append(_row("CENTRED  %s, bar %.2f" % (CENTRED, BAR_CONTROL), ctl))
    L.append("BTC joined longs, beside, not graded (bar %.2f; from %s UTC):" % (BAR_BTC, _utc(t_btc)))
    L.append(_row("OLD      %s" % OLD, b_old))
    L.append(_row("CENTRED  %s" % CENTRED, b_cen))
    graded = old["n"] >= NEED
    rules = [("1. OLD at least %.1fR above CENTRED %.2f" % (MARGIN_R, BAR_CENTRED),
              old["sum_r"] >= cen["sum_r"] + MARGIN_R, "%+.2fR against %+.2fR (margin %+.2fR)"
              % (old["sum_r"], cen["sum_r"], old["sum_r"] - cen["sum_r"])),
             ("2. OLD above CENTRED %.2f (the pickiness control)" % BAR_CONTROL,
              old["sum_r"] > ctl["sum_r"], "%+.2fR against %+.2fR" % (old["sum_r"], ctl["sum_r"])),
             ("3. OLD above zero", old["sum_r"] > 0.0, "%+.2fR" % old["sum_r"]),
             ("4. OLD's worst fall no deeper than CENTRED %.2f's by more than %.1fR" % (BAR_CENTRED, FALL_SLACK_R),
              old["fall_r"] >= cen["fall_r"] - FALL_SLACK_R, "%+.2fR against %+.2fR" % (old["fall_r"], cen["fall_r"]))]
    L.append("The pass rule (all four, over the same days):")
    for text, ok, detail in rules:
        L.append("  %-70s %s  %s" % (text, ("holds" if ok else "FAILS") if graded else "(not graded)", detail))
    holds = [bool(ok) for _t, ok, _d in rules]
    if not graded:
        if today >= LAST_DAY:
            verdict = "too few to read"
            L.append("too few to read: %d of %d closed joined ETH longs on OLD by 8 Jun 2027. No verdict; the owner decides "
                     "whether to extend." % (old["n"], NEED))
        else:
            verdict = None
            L.append("no verdict: %d of %d" % (old["n"], NEED))
    else:
        if all(holds):
            verdict = "pass"
            L.append("VERDICT: PASS (all four). It says only that ETH did better on the old Lead over these months; it is "
                     "not a proven edge and changes nothing by itself.")
        elif holds[0] and not holds[1]:
            verdict = "pickier filter, not the old helper"
            L.append("VERDICT: not shown: \"pickier filter, not the old helper\" (1 holds, 2 fails); the step it supports "
                     "is a bar change, not a second Lead.")
        else:
            verdict = "not shown"
            L.append("VERDICT: not shown.")
        L.append("(%d closed on OLD; the 30th closed %s UTC. The registered read is the first daily check after it.)"
                 % (old["n"], _utc(sorted(old["t_out"])[NEED - 1])))
    cells = {"old": old, "centred": cen, "control": ctl, "btc_old": b_old, "btc_centred": b_cen}
    return L, {"first_bar_ms": {ETH: t_eth, BTC: t_btc}, "graded": graded, "holds": holds if graded else None,
               "verdict": verdict, "cells": dict((k, dict((x, v[x]) for x in ("n", "sum_r", "fall_r", "open", "no_lead",
                                                                               "no_r"))) for k, v in cells.items())}


def main(argv=None):
    ap = argparse.ArgumentParser(description="H152's forward read (read only)")
    ap.add_argument("state", help="path to the shadow books' state file (data/shadow_state.json on the Mind 15 box)")
    ap.add_argument("--today", help="the day of the read, YYYY-MM-DD (default: today, UTC)")
    a = ap.parse_args(argv)
    with open(a.state, encoding="utf-8") as fh:                  # opened for reading only
        sst = json.load(fh)
    lines, _res = read(sst, date.fromisoformat(a.today) if a.today else None)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
