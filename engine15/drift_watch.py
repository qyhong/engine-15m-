# -*- coding: utf-8 -*-
"""Drift alarm for the Setups book (owner, 7 Dec 2026: "Can we start B and C"; docs/CLOSED_LOOP_AUDIT.md fix B).

Alert only, read only: it changes no book, stop, setting or feed. It compares the last WINDOW closed trades of the trail
Setups book (b_trail_setups, the book the vault copies on BTC and ETH, pooled, both sides) with the same book's runs of
WINDOW trades on history (engine15/drift_bands.json, built by research/build_drift_bands.py):
  LOW: the live run's summed R is below history's 5th percentile, or its share won is below history's 5th percentile.
  BACK: after LOW, both are at or above history's 10th percentile again (a gap between the two levels, so one trade
        either way cannot make the alarm flicker).
Live trades: setups.json "closed_setups" of BTC and ETH opened at or after that market's exit_rule_from_utc (the
trail era), in close order, with their "r" (result in R of the first stop). Fewer than WINDOW: no reading, no card.
Live R is the result against the first stop; history's R has costs in. Close, not identical.
"""
import json
import os

BANDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "drift_bands.json")
MARKETS = ("BTCUSDT", "ETHUSDT")


def load_bands(path=None):
    """The band dict, or None when it cannot be read or misses a level."""
    try:
        with open(path or BANDS, encoding="utf-8") as f:
            b = json.load(f)
    except (OSError, ValueError):
        return None
    need = ("window", "sum_r_p05", "sum_r_p10", "won_pct_p05", "won_pct_p10")
    return b if isinstance(b, dict) and all(isinstance(b.get(k), (int, float)) for k in need) else None


def live_trades(setups):
    """[(closed_utc, symbol, r)] of the trail era, in close order; [] when setups.json is not shaped as expected."""
    if not isinstance(setups, dict):
        return []
    since = {}
    for m in setups.get("markets") or []:
        if isinstance(m, dict) and m.get("symbol") in MARKETS and m.get("exit_rule") == "trail":
            since[m["symbol"]] = m.get("exit_rule_from_utc") or ""
    out = []
    for t in setups.get("closed_setups") or []:
        if not isinstance(t, dict):
            continue
        sym, r, op, cl = t.get("symbol"), t.get("r"), t.get("opened_utc"), t.get("closed_utc")
        if sym in since and isinstance(r, (int, float)) and isinstance(op, str) and isinstance(cl, str) and op >= since[sym]:
            out.append((cl, sym, float(r)))
    out.sort(key=lambda x: x[0])
    return out


def view(setups, bands):
    """{"n", "sum_r", "won_pct", "low", "fine", "last_closed"} over the last window trades; None below window trades."""
    if not bands:
        return None
    w = int(bands["window"])
    tr = live_trades(setups)
    if len(tr) < w:
        return None
    r = [x[2] for x in tr[-w:]]
    s, won = sum(r), 100.0 * sum(1 for x in r if x > 0) / w
    return {"n": w, "sum_r": round(s, 2), "won_pct": round(won, 1), "last_closed": tr[-1][0],
            "low": s < bands["sum_r_p05"] or won < bands["won_pct_p05"],
            "fine": s >= bands["sum_r_p10"] and won >= bands["won_pct_p10"]}


def update(prev, setups, bands):
    """-> (state {"low": bool, "last_closed"}, card or None). One card on entering LOW, one on BACK."""
    prev = prev if isinstance(prev, dict) else {}
    v = view(setups, bands)
    if v is None:
        return prev, None
    was = bool(prev.get("low"))
    st = {"low": was, "last_closed": v["last_closed"]}
    if not was and v["low"]:
        st["low"] = True
        return st, (u"⚠️ <b>Setups book running below its history</b>\n"
                    u"Last %d closed BTC/ETH trades: <b>%+.1fR</b>, %.0f%% won.\n"
                    u"On history, 95%% of runs of %d did better than %+.1fR or %.0f%% won (typical: %+.1fR, %.0f%%).\n"
                    u"Nothing was changed: this is an alert, look at the trades."
                    % (v["n"], v["sum_r"], v["won_pct"], v["n"], bands["sum_r_p05"], bands["won_pct_p05"],
                       bands.get("sum_r_median", 0.0), bands.get("won_pct_median", 0.0)))
    if was and v["fine"]:
        st["low"] = False
        return st, (u"✅ <b>Setups book back inside its history</b>\n"
                    u"Last %d closed BTC/ETH trades: %+.1fR, %.0f%% won." % (v["n"], v["sum_r"], v["won_pct"]))
    return st, None
