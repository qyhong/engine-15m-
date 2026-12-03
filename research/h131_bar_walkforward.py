# -*- coding: utf-8 -*-
"""H131 (registered 3 Dec 2026, 04:40 UTC, before this file): do the members' Lead bars (BTC 5.0, ETH 3.0) hold out of
sample? Per coin, the bar (0..8, join when lead_dir >= bar) with the largest summed R on the first half (setups opened
before 8 Jun 2023; ties: the lower bar) is judged on the second half: "holds" only if it makes more than zero R there
AND more than joining every setup does there. Reads H130's per-setup files (opening Lead at the deciding close);
runs no book. Research only; changes nothing. History cannot prove that any bar has an edge.

    py -3 -X utf8 research/h131_bar_walkforward.py
"""
import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "research", "out", "h130_metals_members")
OUT = os.path.join(ROOT, "research", "out", "h131_bar_walkforward")
COINS = ("BTCUSDT", "ETHUSDT")
TODAY = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}          # the vault's bars on 3 Dec 2026
BARS = tuple(float(b) for b in range(9))          # 0, 1, ..., 8
MID, HOLD = "2023-06-08", "2025-11-11"            # as H126 / H130
SEGS = ("h1", "h2", "holdout", "all")


def ms(day):
    return pd.Timestamp(day, tz="UTC").value // 10 ** 6


def cell(x):
    return {"n": int(len(x)), "sum_r": float(x.r_mult.sum())}


def cut(tr, bar=None):
    """{segment: {n, sum_r}} of the setups with lead_dir >= bar (None: every setup)."""
    x = tr if bar is None else tr[tr.lead_dir >= bar]
    return {"h1": cell(x[x.t_in_ms < ms(MID)]), "h2": cell(x[x.t_in_ms >= ms(MID)]),
            "holdout": cell(x[x.t_in_ms >= ms(HOLD)]), "all": cell(x)}


def best(table, seg):
    """The bar with the largest summed R in `seg`; ties go to the lower bar (BARS ascend, max keeps the first)."""
    return max(BARS, key=lambda b: table[b][seg]["sum_r"])


def coin_result(coin):
    tr = pd.read_csv(os.path.join(SRC, "trades_trail_%s.csv" % coin))
    assert tr.lead_dir.notna().all() and tr.r_mult.notna().all() and (tr.coin == coin).all()
    table = dict((b, cut(tr, b)) for b in BARS)
    every = cut(tr)
    pick, rev = best(table, "h1"), best(table, "h2")
    p, e = table[pick], every
    checks = {"pick_h2_above_0": p["h2"]["sum_r"] > 0, "pick_h2_above_every_setup_h2": p["h2"]["sum_r"] > e["h2"]["sum_r"]}
    return {"setups": int(len(tr)), "every_setup": every, "candidates": dict(("%.1f" % b, table[b]) for b in BARS),
            "pick": pick, "pick_cells": p, "pick_is_todays_bar": pick == TODAY[coin], "todays_bar": TODAY[coin],
            "todays_bar_cells": table[TODAY[coin]], "checks": checks,
            "verdict": "holds" if all(checks.values()) else "not shown to hold",
            "reverse_described_only": {"pick_on_h2": rev, "its_h2": table[rev]["h2"], "its_h1": table[rev]["h1"],
                                       "every_setup_h1": every["h1"],
                                       "above_0_and_above_every_setup_in_h1": bool(
                                           table[rev]["h1"]["sum_r"] > 0
                                           and table[rev]["h1"]["sum_r"] > every["h1"]["sum_r"])}}


def main():
    os.makedirs(OUT, exist_ok=True)
    res = {"source": "research/out/h130_metals_members/trades_trail_<coin>.csv", "mid": MID, "holdout_from": HOLD,
           "bars": list(BARS), "rule": "join when lead_dir >= bar; pick on h1 by largest summed R, ties to the lower bar",
           "coins": dict((c, coin_result(c)) for c in COINS)}
    with open(os.path.join(OUT, "result.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, indent=1)
    f = lambda c: "%5d %+8.1fR" % (c["n"], c["sum_r"])                    # noqa: E731
    for coin in COINS:
        r = res["coins"][coin]
        print("\n%s: %d setups (history; no result here is a proven edge)" % (coin, r["setups"]))
        print("  %-9s | %-15s | %-15s | %-15s | %-15s" % ("bar", "first half", "second half", "holdout", "all"))
        for name, row in [("every", r["every_setup"])] + [(k, v) for k, v in r["candidates"].items()]:
            mark = (" <- first-half pick" if name == "%.1f" % r["pick"] else "") + (
                " (today's bar)" if name == "%.1f" % r["todays_bar"] else "")
            print("  %-9s | %s | %s | %s | %s%s" % (name, f(row["h1"]), f(row["h2"]), f(row["holdout"]), f(row["all"]), mark))
        p, e, t, v = r["pick_cells"], r["every_setup"], r["todays_bar_cells"], r["reverse_described_only"]
        print("  pick %.1f (today's bar: %s): h1 %+.1fR, h2 %+.1fR; every setup h2 %+.1fR; checks %s -> %s" % (
            r["pick"], "yes" if r["pick_is_todays_bar"] else "no, %.1f" % r["todays_bar"], p["h1"]["sum_r"],
            p["h2"]["sum_r"], e["h2"]["sum_r"], r["checks"], r["verdict"].upper()))
        print("  today's bar %.1f: h2 %+.1fR (%d), holdout %+.1fR (%d)" % (
            r["todays_bar"], t["h2"]["sum_r"], t["h2"]["n"], t["holdout"]["sum_r"], t["holdout"]["n"]))
        print("  reverse (described only): second-half pick %.1f, h2 %+.1fR, h1 %+.1fR against every setup h1 %+.1fR" % (
            v["pick_on_h2"], v["its_h2"]["sum_r"], v["its_h1"]["sum_r"], v["every_setup_h1"]["sum_r"]))


if __name__ == "__main__":
    main()
