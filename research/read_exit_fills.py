# -*- coding: utf-8 -*-
"""H149: what member exits really cost (registered 8 Dec 2026 before any row existed; research/HYPOTHESES.md H149).

Reads the exit-fills CSV the AI Trading session exports from the vault (one row per member exit; vault side, that
session's, on the owner's yes). Mind 15 never reads the vault itself: this script reads only the file it is given.
Columns: coin, side, exit kind, trade opened utc, exit utc, meant price, avg price, slippage_bps_positive_worse,
fee bps of notional (an empty cell = unknown). Header names are matched loosely (case, spaces, "_"). A column that
would carry member figures (member, account, amount, quantity...) is ignored and never printed.

Per (exit kind, side) and for all rows pooled: count, mean and median slippage (bps, positive = worse), mean fee (bps of
notional), mean slippage + fee, the share of rows with an unknown slippage or fee, every row with slippage over 100 bps
(for a look by hand), and the cost in R per trade at the trade's own stop distance when it is found in the trail Setups
book's trade files (--trades DIR: shadow_trades_b_trail_setups_<COIN>USDT.csv), otherwise at 300 bps (said so).
Compared with the paper book's 10 bps a side (CFG["cost_side"] 0.0010, fee and slippage together).

Reading lines (fixed in H149, all rows pooled, rows with both slippage and fee known): under 30 "too few to read";
mean slippage + fee above 25 bps "worrying"; at or below 10 "within what the paper book assumes"; else "worse than
paper but under the line". Descriptive: it changes nothing.

    python research/read_exit_fills.py EXPORT.csv [--trades out/live] [--json]
"""
import argparse
import csv
import json
import os
import statistics
import sys
from datetime import datetime, timezone

PAPER_BPS = 10.0            # CFG["cost_side"] 0.0010 a side, fee and slippage together (tests check it matches)
MIN_N = 30
WORRY_BPS = 25.0
HAND_BPS = 100.0
DEFAULT_STOP_BPS = 300.0
MATCH_MIN = 60              # a book trade opened at most this long before the row's "trade opened utc" (late joins)

FIELDS = {                  # our name -> accepted header names (normalised: lower case, non-alphanumerics -> "_")
    "coin": ("coin", "symbol", "market", "asset"),
    "side": ("side", "position_side"),
    "kind": ("exit_kind", "kind", "exit_type", "exit"),
    "opened": ("trade_opened_utc", "opened_utc", "trade_opened", "opened"),
    "exit_utc": ("exit_utc", "exited_utc", "exit_time_utc", "closed_utc"),
    "meant": ("meant_price", "meant", "intended_price", "expected_price"),
    "avg": ("avg_price", "average_price", "fill_price", "avg"),
    "slip": ("slippage_bps_positive_worse", "slippage_bps", "slippage"),
    "fee": ("fee_bps_of_notional", "fee_bps", "fee"),
}
PRIVATE = ("member", "account", "user", "amount", "qty", "quantity", "size", "notional_usd", "usd", "pnl", "email")


def _norm(h):
    return "".join(c if c.isalnum() else "_" for c in str(h or "").strip().lower()).strip("_").replace("__", "_")


def _num(x):
    try:
        v = float(str(x).strip())
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def _coin(x):
    c = str(x or "").strip().upper().replace("/", "").replace("-", "").replace("_", "")
    for tail in ("PERP", "USDT", "USD"):
        if c.endswith(tail) and len(c) > len(tail):
            c = c[:-len(tail)]
    return c


def _side(x):
    s = str(x or "").strip().upper()
    return {"L": "LONG", "S": "SHORT", "1": "LONG", "-1": "SHORT"}.get(s, s)


def _ms(x):
    s = str(x or "").strip().replace("T", " ").rstrip("Z").strip()
    if "+" in s[10:]:
        s = s[:10] + s[10:].split("+")[0]
    s = s.split(".")[0]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return int(datetime.strptime(s, fmt).replace(tzinfo=timezone.utc).timestamp() * 1000)
        except ValueError:
            pass
    return None


def read_rows(path):
    """-> (rows, ignored private headers). Each row: coin, side, kind, opened, exit_utc, meant, avg, slip, fee,
    slip_derived. Raises ValueError when a needed column is missing."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.reader(fh)
        head = next(rd, None)
        if not head:
            raise ValueError("empty file")
        names = [_norm(h) for h in head]
        col, ignored = {}, []
        for i, n in enumerate(names):
            for k, alts in FIELDS.items():
                if k not in col and n in alts:
                    col[k] = i
                    break
            else:
                if any(p in n for p in PRIVATE):
                    ignored.append(n)
        missing = [k for k in ("coin", "side", "kind", "slip", "fee") if k not in col]
        if missing:
            raise ValueError("missing column(s): %s (header: %s)" % (", ".join(missing), ", ".join(names)))
        rows = []
        for raw in rd:
            if not raw or not any(c.strip() for c in raw):
                continue
            g = lambda k: raw[col[k]] if k in col and col[k] < len(raw) else ""   # noqa: E731
            r = {"coin": _coin(g("coin")), "side": _side(g("side")), "kind": str(g("kind")).strip().upper() or "?",
                 "opened": str(g("opened")).strip(), "exit_utc": str(g("exit_utc")).strip(),
                 "meant": _num(g("meant")), "avg": _num(g("avg")), "slip": _num(g("slip")), "fee": _num(g("fee")),
                 "slip_derived": False}
            if r["slip"] is None and r["meant"] and r["avg"] is not None and r["side"] in ("LONG", "SHORT"):
                sign = 1.0 if r["side"] == "LONG" else -1.0          # a long's exit sells: a lower price is worse
                r["slip"] = round(sign * (r["meant"] - r["avg"]) / r["meant"] * 1e4, 4)
                r["slip_derived"] = True
            rows.append(r)
    return rows, ignored


def load_stops(trades_dir, coins):
    """-> {(coin, side): [(t_in_ms, stop_bps), ...]} from the trail Setups book's trade files (read only)."""
    out = {}
    for c in sorted(set(coins)):
        p = os.path.join(trades_dir, "shadow_trades_b_trail_setups_%sUSDT.csv" % c)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8", newline="") as fh:
            for t in csv.DictReader(fh):
                p_in, stop, t_in = _num(t.get("p_in")), _num(t.get("stop0")), _num(t.get("t_in_ms"))
                side = {"1": "LONG", "-1": "SHORT"}.get(str(t.get("side", "")).strip())
                if p_in and stop and t_in and side and abs(p_in - stop) > 0:
                    out.setdefault((c, side), []).append((int(t_in), abs(p_in - stop) / p_in * 1e4))
    for v in out.values():
        v.sort()
    return out


def stop_bps(r, stops):
    """The stop distance of the book trade behind this exit, or None."""
    o = _ms(r["opened"])
    if o is None:
        return None
    best = None
    for t_in, bps in stops.get((r["coin"], r["side"]), []):
        if o - MATCH_MIN * 60000 <= t_in <= o + 60000:
            best = bps                                            # the latest one opened before the member's trade
    return best


def verdict(n, mean_cost):
    if n < MIN_N or mean_cost is None:
        return "too few to read"
    if mean_cost > WORRY_BPS:
        return "worrying"
    if mean_cost <= PAPER_BPS:
        return "within what the paper book assumes"
    return "worse than paper but under the line"


def _mean(xs):
    return round(statistics.mean(xs), 2) if xs else None


def summary(rows):
    slips = [r["slip"] for r in rows if r["slip"] is not None]
    fees = [r["fee"] for r in rows if r["fee"] is not None]
    both = [r for r in rows if r["slip"] is not None and r["fee"] is not None]
    cost = [r["slip"] + r["fee"] for r in both]
    own = [(r["slip"] + r["fee"]) / r["stop_bps"] for r in both if r.get("stop_bps")]
    dflt = [(r["slip"] + r["fee"]) / DEFAULT_STOP_BPS for r in both if not r.get("stop_bps")]
    mc = _mean(cost)
    return {"n": len(rows), "n_known": len(both),
            "slip_mean_bps": _mean(slips), "slip_median_bps": round(statistics.median(slips), 2) if slips else None,
            "fee_mean_bps": _mean(fees), "cost_mean_bps": mc,
            "unknown_share": round(1.0 - len(both) / len(rows), 3) if rows else None,
            "slip_derived": sum(1 for r in rows if r["slip_derived"]),
            "cost_r_mean": round(statistics.mean(own + dflt), 4) if own or dflt else None,
            "r_own_stop": len(own), "r_at_300bps": len(dflt),
            "excess_bps": round(mc - PAPER_BPS, 2) if mc is not None else None,
            "excess_r_at_300bps": round((mc - PAPER_BPS) / DEFAULT_STOP_BPS, 4) if mc is not None else None,
            "verdict": verdict(len(both), mc)}


def read(path, trades_dir=None):
    rows, ignored = read_rows(path)
    stops = load_stops(trades_dir, [r["coin"] for r in rows]) if trades_dir else {}
    for r in rows:
        r["stop_bps"] = stop_bps(r, stops) if stops else None
    groups = {}
    for r in rows:
        groups.setdefault("%s %s" % (r["kind"], r["side"]), []).append(r)
    hand = [{k: r[k] for k in ("coin", "side", "kind", "opened", "exit_utc", "meant", "avg", "slip", "fee")}
            for r in rows if r["slip"] is not None and r["slip"] > HAND_BPS]
    return {"file": os.path.basename(path), "paper_bps_a_side": PAPER_BPS, "all": summary(rows),
            "groups": {k: summary(v) for k, v in sorted(groups.items())}, "over_100bps": hand,
            "ignored_columns": ignored}


def _f(x, fmt="%+.1f"):
    return "?" if x is None else fmt % x


def report(res):
    a = res["all"]
    out = ["H149 exit fills: %s (paper assumes %.0f bps a side, fee and slippage together)" % (res["file"], PAPER_BPS)]
    if res["ignored_columns"]:
        out.append("Ignored columns (member figures, never read): %d" % len(res["ignored_columns"]))
    out.append("")
    out.append("%-26s %5s %8s %8s %7s %9s %8s %9s" % ("exit kind / side", "n", "slip avg", "slip med", "fee avg",
                                                     "slip+fee", "unknown", "R/trade"))
    for name, s in list(res["groups"].items()) + [("ALL", a)]:
        out.append("%-26s %5d %8s %8s %7s %9s %7s%% %9s" % (
            name[:26], s["n"], _f(s["slip_mean_bps"]), _f(s["slip_median_bps"]), _f(s["fee_mean_bps"], "%.1f"),
            _f(s["cost_mean_bps"]), _f(None if s["unknown_share"] is None else 100 * s["unknown_share"], "%.0f"),
            _f(s["cost_r_mean"], "%+.3f")))
    out.append("")
    out.append("R per trade: at the trade's own stop for %d exits, at %.0f bps (stop not found) for %d."
               % (a["r_own_stop"], DEFAULT_STOP_BPS, a["r_at_300bps"]))
    if a["slip_derived"]:
        out.append("Slippage taken from the two prices (cell empty): %d rows." % a["slip_derived"])
    if a["excess_bps"] is not None:
        out.append("Against paper: %s bps an exit beyond the 10 bps (%s R a trade at a 300 bps stop)."
                   % (_f(a["excess_bps"]), _f(a["excess_r_at_300bps"], "%+.3f")))
    out.append("")
    out.append("Exits with slippage over 100 bps (look by hand): %d" % len(res["over_100bps"]))
    for h in res["over_100bps"]:
        out.append("  %s %s %s opened %s exit %s meant %s got %s slip %s bps fee %s bps"
                   % (h["coin"], h["side"], h["kind"], h["opened"] or "?", h["exit_utc"] or "?", _f(h["meant"], "%g"),
                      _f(h["avg"], "%g"), _f(h["slip"]), _f(h["fee"], "%.1f")))
    out.append("")
    out.append("Per group (description only): " + "; ".join("%s: %s" % (k, s["verdict"]) for k, s in res["groups"].items()))
    out.append("VERDICT (all exits, %d with slippage and fee known): %s" % (a["n_known"], a["verdict"]))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv")
    ap.add_argument("--trades", help="folder with shadow_trades_b_trail_setups_<COIN>USDT.csv (for each trade's stop)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    res = read(a.csv, a.trades)
    print(json.dumps(res, indent=1) if a.json else report(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
