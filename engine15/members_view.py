# -*- coding: utf-8 -*-
"""The members' copy of the Setups book, and a drift alarm on it (plan M1 + M10, owner 7 Dec 2026: "Ok do the 10 tasks").

Alert only, read only: it changes no book, stop, setting or feed, and it is not the vault. It replays, on paper, which
of the trail Setups book's BTC/ETH setups the VIP members' vault takes, by the join rule the AI Trading session gave on
8 Dec 2026 (live vault settings, main 9ae53c0; rules only, no member figures):
  1. Lead bar per coin, strictly above, at the join only: BTC 5.0, ETH 3.0. A LONG joins if lead_pts > +bar. A setup
     with no Lead is not joined.
  2. Longs only (both members since 3 Dec 2026 07:26:50Z). Shorts are never joined.
  3. Re-entry rule: after a member's position on a coin ends at a LOSING FIRST stop (the first stop, never moved, filled
     on the losing side), the NEXT setup on that coin is skipped if the book says opened_by = FORCED. Only that one
     setup, and only if the stop filled at most 24 h before it opened (plus 15 min of lag after its opening).
Left out (they decide how a member joins, rarely whether): the entry window / 0.35R near-entry / resting limit checks,
the 1R-past and trail-active skips, the one-position-per-coin ($10 flat) check and the 300 s wait. Here a joined setup
earns the book's own R. So the copy counts a few setups the vault would have skipped: close to, not equal to, what the
members really get (the AI Trading session asked, 8 Dec, that every place showing it says so). Its cards follow the
owner's night rule (held 22:00-07:00 SGT, telegram_notify.hold_or_send).

Where the facts come from: the feed's memory (data/vault_feed_state.json, "pos": the Lead and the word the vault was
told for the open setup, read only) while a setup is open; setups.json "closed_setups" when it ends ("r", "why_out":
"STOP" = the first stop, never trailed; "TRAIL_STOP" = moved). A setup this service never saw open (it opened and closed
between two checks, or before this module started) counts as "Lead unknown": not joined, as the vault does.

The alarm: the members' last WINDOW joined trades against the same rule's runs on history (engine15/members_bands.json,
research/build_members_bands.py; H135 candidate A), LOW below history's 5th percentile of summed R or share won, BACK
at or above the 10th on both. The members trade about 75 times a year, so the first reading comes after WINDOW trades.
"""
import json
import os

BANDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "members_bands.json")
MARKETS = ("BTCUSDT", "ETHUSDT")
BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}
LONGS_ONLY_FROM = "2026-12-03T07:26:50Z"
LAG_MIN, MAX_HOURS = 15, 24
KEEP = 300                       # settled setups kept in the state


def _ms(s):
    from datetime import datetime, timezone
    try:
        return int(datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def load_bands(path=None):
    try:
        with open(path or BANDS, encoding="utf-8") as f:
            b = json.load(f)
    except (OSError, ValueError):
        return None
    need = ("window", "sum_r_p05", "sum_r_p10", "won_pct_p05", "won_pct_p10")
    return b if isinstance(b, dict) and all(isinstance(b.get(k), (int, float)) for k in need) else None


def note_open(seen, feed):
    """Remember the Lead and the word the vault was told for each open BTC/ETH setup (first value wins; a missing one
    is filled in later)."""
    pos = (feed or {}).get("pos") if isinstance(feed, dict) else None
    for sym, p in (pos or {}).items() if isinstance(pos, dict) else []:
        if sym not in MARKETS or not isinstance(p, dict) or p.get("side") not in ("LONG", "SHORT"):
            continue
        op = p.get("opened_utc")
        if not isinstance(op, str):
            continue
        rec = seen.setdefault("%s|%s" % (sym, op), {"side": p.get("side"), "lead": None, "by": None})
        if rec.get("lead") is None and isinstance(p.get("lead_pts"), (int, float)):
            rec["lead"] = float(p["lead_pts"])
        if rec.get("by") is None and p.get("opened_by") in ("ENTER", "FORCED", "FLIP"):
            rec["by"] = p["opened_by"]
    return seen


def decide(sym, side, opened, lead, by, prior):
    """-> (joined, why). `prior`: the settled setup on this coin just before this one, or None."""
    if side != "LONG":
        return False, "short (members take longs only)" if opened >= LONGS_ONLY_FROM else "short"
    if lead is None:
        return False, "Lead unknown"
    if not lead > BARS[sym]:
        return False, "Lead %.1f not above %.1f" % (lead, BARS[sym])
    if by == "FORCED" and prior and prior.get("joined") and prior.get("why_out") == "STOP" \
            and isinstance(prior.get("r"), (int, float)) and prior["r"] < 0:
        o, c = _ms(opened), _ms(prior.get("closed_utc"))
        if o is not None and c is not None and o - MAX_HOURS * 3600000 <= c <= o + LAG_MIN * 60000:
            return False, "FORCED after a losing first stop"
    return True, "joined"


def settle(state, setups):
    """Settle every closed BTC/ETH setup not settled yet (oldest opening first). Returns the state."""
    done = state.setdefault("settled", [])
    keys = set("%s|%s" % (x["symbol"], x["opened_utc"]) for x in done)
    seen = state.setdefault("seen", {})
    since = state.get("since") or ""
    new = []
    for t in (setups or {}).get("closed_setups") or [] if isinstance(setups, dict) else []:
        if not isinstance(t, dict) or t.get("symbol") not in MARKETS:
            continue
        op, cl, r = t.get("opened_utc"), t.get("closed_utc"), t.get("r")
        k = "%s|%s" % (t.get("symbol"), op)
        if k in keys or not isinstance(op, str) or not isinstance(cl, str) or not isinstance(r, (int, float)):
            continue
        if k not in seen and op < since:                 # ended before this module watched it open: not ours to judge
            continue
        new.append(t)
    for t in sorted(new, key=lambda x: (x["opened_utc"], x["symbol"])):
        sym, op = t["symbol"], t["opened_utc"]
        rec = seen.pop("%s|%s" % (sym, op), {})
        prior = next((x for x in reversed(done) if x["symbol"] == sym and x["opened_utc"] < op), None)
        joined, why = decide(sym, t.get("side"), op, rec.get("lead"), rec.get("by"), prior)
        done.append({"symbol": sym, "side": t.get("side"), "opened_utc": op, "closed_utc": t["closed_utc"],
                     "r": float(t["r"]), "why_out": t.get("why_out"), "lead": rec.get("lead"), "by": rec.get("by"),
                     "joined": joined, "why": why})
    done.sort(key=lambda x: (x["opened_utc"], x["symbol"]))
    del done[:-KEEP]
    if len(seen) > 50:                                    # a setup that never shows up closed (should not happen)
        for k in sorted(seen)[:-50]:
            seen.pop(k)
    return state


def view(state, bands):
    if not bands:
        return None
    w = int(bands["window"])
    tr = sorted((x for x in state.get("settled", []) if x.get("joined")), key=lambda x: x["closed_utc"])
    if len(tr) < w:
        return None
    r = [x["r"] for x in tr[-w:]]
    s, won = sum(r), 100.0 * sum(1 for x in r if x > 0) / w
    return {"n": w, "sum_r": round(s, 2), "won_pct": round(won, 1), "last_closed": tr[-1]["closed_utc"],
            "low": s < bands["sum_r_p05"] or won < bands["won_pct_p05"],
            "fine": s >= bands["sum_r_p10"] and won >= bands["won_pct_p10"]}


def update(prev, setups, feed, bands, now_utc=None):
    """-> (state, card or None). One card on entering LOW, one on BACK."""
    st = prev if isinstance(prev, dict) else {}
    if not st.get("since"):
        from datetime import datetime, timezone
        st["since"] = now_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    note_open(st.setdefault("seen", {}), feed)
    settle(st, setups)
    v = view(st, bands)
    if v is None:
        return st, None
    was = bool(st.get("low"))
    if not was and v["low"]:
        st["low"] = True
        return st, (u"⚠️ <b>Members' trades running below their history</b>\n"
                    u"Last %d BTC/ETH setups the members' rule takes (longs, Lead above the bar): <b>%+.1fR</b>, %.0f%% won.\n"
                    u"On history, 95%% of runs of %d did better than %+.1fR or %.0f%% won (typical: %+.1fR, %.0f%%).\n"
                    u"Paper copy of the join rule, close to but not the members' real results (it leaves out the vault's price "
                    u"checks and its one-position-per-coin check, so it counts a few setups members did not get). "
                    u"Nothing was changed: this is an alert, look at the trades."
                    % (v["n"], v["sum_r"], v["won_pct"], v["n"], bands["sum_r_p05"], bands["won_pct_p05"],
                       bands.get("sum_r_median", 0.0), bands.get("won_pct_median", 0.0)))
    if was and v["fine"]:
        st["low"] = False
        return st, (u"✅ <b>Members' trades back inside their history</b>\n"
                    u"Last %d setups the members' rule takes (paper copy): %+.1fR, %.0f%% won." % (v["n"], v["sum_r"], v["won_pct"]))
    return st, None
